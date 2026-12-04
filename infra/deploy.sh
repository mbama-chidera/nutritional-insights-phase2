#!/usr/bin/env bash
# One-shot Azure deployment for Nutritional Insights (Phase 3).
#
# Prereqs: Azure CLI (az login), Azure Functions Core Tools v4 (func), Node.js (npx),
#          Python 3.11 locally is not required (remote build).
# Usage:   ./infra/deploy.sh                # uses defaults below, override with env vars
#          PREFIX=mygroup LOCATION=canadacentral ./infra/deploy.sh
set -euo pipefail

PREFIX="${PREFIX:-nutri$RANDOM}"
LOCATION="${LOCATION:-eastus}"
RG="${RG:-${PREFIX}-rg}"
STORAGE="${STORAGE:-$(echo "${PREFIX}st" | tr -cd 'a-z0-9' | cut -c1-24)}"
COSMOS="${COSMOS:-${PREFIX}-cosmos}"
FUNC="${FUNC:-${PREFIX}-func}"
SWA="${SWA:-${PREFIX}-web}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"

echo "==> Resource group $RG ($LOCATION)"
az group create -n "$RG" -l "$LOCATION" -o none

echo "==> Storage account $STORAGE (encryption at rest is always on; HTTPS only; no public blobs)"
az storage account create -n "$STORAGE" -g "$RG" -l "$LOCATION" --sku Standard_LRS --kind StorageV2 \
  --https-only true --min-tls-version TLS1_2 --allow-blob-public-access false -o none
STORAGE_CS=$(az storage account show-connection-string -n "$STORAGE" -g "$RG" --query connectionString -o tsv)
az storage container create -n datasets --connection-string "$STORAGE_CS" -o none

echo "==> Cosmos DB $COSMOS (serverless, encrypted at rest by default)"
az cosmosdb create -n "$COSMOS" -g "$RG" --locations regionName="$LOCATION" \
  --capabilities EnableServerless --default-consistency-level Session --minimal-tls-version Tls12 -o none
az cosmosdb sql database create -a "$COSMOS" -g "$RG" -n nutrition -o none
for c in users cache; do
  az cosmosdb sql container create -a "$COSMOS" -g "$RG" -d nutrition -n "$c" -p /id -o none
done
COSMOS_ENDPOINT=$(az cosmosdb show -n "$COSMOS" -g "$RG" --query documentEndpoint -o tsv)
COSMOS_KEY=$(az cosmosdb keys list -n "$COSMOS" -g "$RG" --query primaryMasterKey -o tsv)

echo "==> Static Web App $SWA"
az staticwebapp create -n "$SWA" -g "$RG" -l eastus2 --sku Free -o none
SWA_HOST=$(az staticwebapp show -n "$SWA" -g "$RG" --query defaultHostname -o tsv)
FRONTEND_URL="https://$SWA_HOST"

echo "==> Function App $FUNC (Flex Consumption, Python 3.11)"
az functionapp create -n "$FUNC" -g "$RG" --storage-account "$STORAGE" \
  --flexconsumption-location "$LOCATION" --runtime python --runtime-version 3.11 -o none
FUNC_HOST=$(az functionapp show -n "$FUNC" -g "$RG" --query defaultHostName -o tsv)
API_BASE="https://$FUNC_HOST"

echo "==> App settings (secrets generated here; move them to Key Vault references for production)"
JWT_SECRET=$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")
PII_HMAC_KEY=$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")
FIELD_KEY=$(python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
az functionapp config appsettings set -n "$FUNC" -g "$RG" -o none --settings \
  "AZURE_STORAGE_CONNECTION_STRING=$STORAGE_CS" "BLOB_CONTAINER=datasets" \
  "COSMOS_ENDPOINT=$COSMOS_ENDPOINT" "COSMOS_KEY=$COSMOS_KEY" "COSMOS_DATABASE=nutrition" \
  "JWT_SECRET=$JWT_SECRET" "PII_HMAC_KEY=$PII_HMAC_KEY" "FIELD_ENCRYPTION_KEY=$FIELD_KEY" \
  "FRONTEND_URL=$FRONTEND_URL" "PUBLIC_API_BASE=$API_BASE" "BLOB_TRIGGER_SOURCE=EventGrid" \
  "GITHUB_CLIENT_ID=${GITHUB_CLIENT_ID:-}" "GITHUB_CLIENT_SECRET=${GITHUB_CLIENT_SECRET:-}" \
  "GOOGLE_CLIENT_ID=${GOOGLE_CLIENT_ID:-}" "GOOGLE_CLIENT_SECRET=${GOOGLE_CLIENT_SECRET:-}"
az functionapp cors add -n "$FUNC" -g "$RG" --allowed-origins "$FRONTEND_URL" -o none
az functionapp update -n "$FUNC" -g "$RG" --set httpsOnly=true -o none

echo "==> Publishing backend code"
(cd "$HERE/backend" && func azure functionapp publish "$FUNC" --python)

echo "==> Event Grid subscription so the blob trigger fires when All_Diets.csv changes"
az provider register --namespace Microsoft.EventGrid -o none
BLOB_KEY=""
for i in 1 2 3 4 5 6; do
  BLOB_KEY=$(az functionapp keys list -n "$FUNC" -g "$RG" --query "systemKeys.blobs_extension" -o tsv 2>/dev/null || true)
  [ -n "$BLOB_KEY" ] && break; sleep 10
done
STORAGE_ID=$(az storage account show -n "$STORAGE" -g "$RG" --query id -o tsv)
az eventgrid event-subscription create -n all-diets-changed --source-resource-id "$STORAGE_ID" \
  --endpoint "$API_BASE/runtime/webhooks/blobs?functionName=Host.Functions.process_dataset&code=$BLOB_KEY" \
  --included-event-types Microsoft.Storage.BlobCreated \
  --subject-begins-with /blobServices/default/containers/datasets/blobs/All_Diets.csv -o none

echo "==> Publishing frontend"
TMP_WEB=$(mktemp -d); cp -r "$HERE/frontend/." "$TMP_WEB/"
echo "window.APP_CONFIG = { API_BASE: \"$API_BASE\" };" > "$TMP_WEB/config.js"
SWA_TOKEN=$(az staticwebapp secrets list -n "$SWA" -g "$RG" --query properties.apiKey -o tsv)
npx --yes @azure/static-web-apps-cli@2 deploy "$TMP_WEB" --deployment-token "$SWA_TOKEN" --env production

echo "==> Uploading dataset (this fires the blob trigger once)"
az storage blob upload --connection-string "$STORAGE_CS" -c datasets -n All_Diets.csv \
  -f "$HERE/data/All_Diets.csv" --overwrite -o none

cat <<DONE

Done.
  Dashboard : $FRONTEND_URL
  API       : $API_BASE/api/health
  OAuth callback URLs to register:
    GitHub  -> $API_BASE/api/auth/github/callback
    Google  -> $API_BASE/api/auth/google/callback
  Then re-run only the app-settings step with GITHUB_/GOOGLE_ client ids and secrets set.
DONE
