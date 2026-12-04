#!/usr/bin/env bash
# Upgrade EXISTING Phase 2 resources to Phase 3 (keeps your Function App, storage and dashboard).
#   ./infra/upgrade_existing.sh <resource-group> <function-app> <data-storage-account> [static-web-app] [container]
# Needs: az (logged in), func (Core Tools v4), python3, npx (only if a Static Web App name is given).
set -euo pipefail
RG="$1"; FUNC="$2"; STORAGE="$3"; SWA="${4:-}"; CONTAINER="${5:-datasets}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
LOCATION=$(az group show -n "$RG" --query location -o tsv)
COSMOS="${COSMOS:-$(echo "${FUNC}-cosmos" | tr -cd 'a-z0-9-' | cut -c1-44)}"

echo "==> Cosmos DB $COSMOS (serverless, encrypted at rest)"
if ! az cosmosdb show -n "$COSMOS" -g "$RG" -o none 2>/dev/null; then
  az cosmosdb create -n "$COSMOS" -g "$RG" --locations regionName="$LOCATION" \
    --capabilities EnableServerless --minimal-tls-version Tls12 -o none
fi
az cosmosdb sql database create -a "$COSMOS" -g "$RG" -n nutrition -o none 2>/dev/null || true
for c in users cache; do
  az cosmosdb sql container create -a "$COSMOS" -g "$RG" -d nutrition -n "$c" -p /id -o none 2>/dev/null || true
done
COSMOS_ENDPOINT=$(az cosmosdb show -n "$COSMOS" -g "$RG" --query documentEndpoint -o tsv)
COSMOS_KEY=$(az cosmosdb keys list -n "$COSMOS" -g "$RG" --query primaryMasterKey -o tsv)

STORAGE_CS=$(az storage account show-connection-string -n "$STORAGE" -g "$RG" --query connectionString -o tsv 2>/dev/null \
  || az storage account show-connection-string -n "$STORAGE" --query connectionString -o tsv)
FUNC_HOST=$(az functionapp show -n "$FUNC" -g "$RG" --query defaultHostName -o tsv)
API_BASE="https://$FUNC_HOST"
FRONTEND_URL="${FRONTEND_URL:-}"
if [ -n "$SWA" ] && [ -z "$FRONTEND_URL" ]; then
  FRONTEND_URL="https://$(az staticwebapp show -n "$SWA" --query defaultHostname -o tsv)"
fi

# Flex Consumption apps have functionAppConfig; they need the Event Grid blob trigger source.
IS_FLEX=$(az functionapp show -n "$FUNC" -g "$RG" --query "properties.functionAppConfig != null" -o tsv 2>/dev/null || echo false)
SOURCE=$([ "$IS_FLEX" = "true" ] && echo EventGrid || echo LogsAndContainerScan)
echo "==> Flex plan: $IS_FLEX -> blob trigger source $SOURCE"

# Keep secrets stable across re-runs.
existing() { az functionapp config appsettings list -n "$FUNC" -g "$RG" --query "[?name=='$1'].value | [0]" -o tsv; }
JWT_SECRET=$(existing JWT_SECRET); [ -n "$JWT_SECRET" ] || JWT_SECRET=$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")
PII_HMAC_KEY=$(existing PII_HMAC_KEY); [ -n "$PII_HMAC_KEY" ] || PII_HMAC_KEY=$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")
FIELD_KEY=$(existing FIELD_ENCRYPTION_KEY); [ -n "$FIELD_KEY" ] || FIELD_KEY=$(python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())")

echo "==> App settings"
az functionapp config appsettings set -n "$FUNC" -g "$RG" -o none --settings \
  "AZURE_STORAGE_CONNECTION_STRING=$STORAGE_CS" "BLOB_CONTAINER=$CONTAINER" "BLOB_NAME=All_Diets.csv" \
  "BLOB_TRIGGER_SOURCE=$SOURCE" "COSMOS_ENDPOINT=$COSMOS_ENDPOINT" "COSMOS_KEY=$COSMOS_KEY" \
  "COSMOS_DATABASE=nutrition" "JWT_SECRET=$JWT_SECRET" "PII_HMAC_KEY=$PII_HMAC_KEY" \
  "FIELD_ENCRYPTION_KEY=$FIELD_KEY" "PUBLIC_API_BASE=$API_BASE" ${FRONTEND_URL:+"FRONTEND_URL=$FRONTEND_URL"}
[ -n "$FRONTEND_URL" ] && az functionapp cors add -n "$FUNC" -g "$RG" --allowed-origins "$FRONTEND_URL" -o none || true

echo "==> Publishing function code"
(cd "$HERE/backend" && func azure functionapp publish "$FUNC" --python)

if [ "$SOURCE" = "EventGrid" ]; then
  echo "==> Event Grid subscription for the blob trigger"
  BLOB_KEY=""
  for i in 1 2 3 4 5 6; do
    BLOB_KEY=$(az functionapp keys list -n "$FUNC" -g "$RG" --query "systemKeys.blobs_extension" -o tsv 2>/dev/null || true)
    [ -n "$BLOB_KEY" ] && break; sleep 10
  done
  STORAGE_ID=$(az storage account show -n "$STORAGE" --query id -o tsv)
  az eventgrid event-subscription create -n all-diets-changed --source-resource-id "$STORAGE_ID" \
    --endpoint "$API_BASE/runtime/webhooks/blobs?functionName=Host.Functions.process_dataset&code=$BLOB_KEY" \
    --included-event-types Microsoft.Storage.BlobCreated \
    --subject-begins-with "/blobServices/default/containers/$CONTAINER/blobs/All_Diets.csv" -o none
fi

if [ -n "$SWA" ]; then
  echo "==> Publishing dashboard to $SWA"
  TMP_WEB=$(mktemp -d); cp -r "$HERE/frontend/." "$TMP_WEB/"
  echo "window.APP_CONFIG = { API_BASE: \"$API_BASE\" };" > "$TMP_WEB/config.js"
  SWA_TOKEN=$(az staticwebapp secrets list -n "$SWA" --query properties.apiKey -o tsv)
  npx --yes @azure/static-web-apps-cli@2 deploy "$TMP_WEB" --deployment-token "$SWA_TOKEN" --env production
fi

echo "==> Re-uploading the current All_Diets.csv once so the blob trigger processes it"
TMP_CSV=$(mktemp --suffix .csv 2>/dev/null || echo /tmp/all_diets_$$.csv)
az storage blob download --connection-string "$STORAGE_CS" -c "$CONTAINER" -n All_Diets.csv -f "$TMP_CSV" -o none --overwrite
az storage blob upload --connection-string "$STORAGE_CS" -c "$CONTAINER" -n All_Diets.csv -f "$TMP_CSV" --overwrite -o none

echo "Done. API: $API_BASE/api/health   Dashboard: ${FRONTEND_URL:-(not deployed)}"
echo "OAuth callbacks: $API_BASE/api/auth/github/callback and $API_BASE/api/auth/google/callback"
