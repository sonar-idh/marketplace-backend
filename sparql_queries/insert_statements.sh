#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

ENDPOINT="${QLEVER_ENDPOINT:-http://localhost:7019}"
TOKEN="${QLEVER_TOKEN:?QLEVER_TOKEN nicht gesetzt}"

QUERIES=(
  insert_lifeDates.rq
  insert_correspondence.rq
  insert_occupationLabels.rq
  insert_relationTypes.rq
)

for q in "${QUERIES[@]}"; do
  echo ">> $q"
  curl -sS --fail-with-body "$ENDPOINT" \
    --data-urlencode "update@$q" \
    --data-urlencode "timeout=3600s" \
    --data-urlencode "access-token=$TOKEN"
  echo
done