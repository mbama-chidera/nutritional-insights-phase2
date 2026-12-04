#!/usr/bin/env bash
# Upload a version of All_Diets.csv to trigger processing (use for the demo).
#   ./infra/upload_dataset.sh <storage-account> <resource-group> data/All_Diets_v2.csv
set -euo pipefail
STORAGE="$1"; RG="$2"; FILE="${3:-data/All_Diets.csv}"
CS=$(az storage account show-connection-string -n "$STORAGE" -g "$RG" --query connectionString -o tsv)
az storage blob upload --connection-string "$CS" -c "${CONTAINER:-datasets}" -n All_Diets.csv -f "$FILE" --overwrite -o none
echo "Uploaded $FILE as All_Diets.csv - watch the 'Caching & Data Processing' panel."
