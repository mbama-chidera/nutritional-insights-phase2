#!/usr/bin/env bash
# Delete every Azure resource created by deploy.sh (avoids ongoing charges).
#   ./infra/cleanup.sh <resource-group>
set -euo pipefail
az group delete -n "$1" --yes --no-wait
echo "Deletion of $1 started."
