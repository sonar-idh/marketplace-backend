#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

ENDPOINT="${QLEVER_ENDPOINT:-http://localhost:7019}"
TOKEN="${QLEVER_ACCESS_TOKEN:?QLEVER_ACCESS_TOKEN nicht gesetzt}"

QUERIES=(  # order matters here: relations first, then dates 
  insert_correspondence.rq
  insert_coeditors.rq
  insert_coauthors.rq
  insert_dates_Kalliope.rq           
  insert_dates_K10plus.rq       
  insert_occupationLabels.rq
  insert_lifeDates.rq
)

for q in "${QUERIES[@]}"; do
  echo ">> $q"
  curl -sS --fail-with-body "$ENDPOINT" \
    --data-urlencode "update@$q" \
    --data-urlencode "timeout=3600s" \
    --data-urlencode "access-token=$TOKEN" | python3 -c '
import sys, json
res = json.load(sys.stdin)
for op in res["operations"]:  # one entry per operation, e.g. DELETE and INSERT
    print("  ", op["delta-triples"]["difference"])'
done