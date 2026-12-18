#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

ENDPOINT="${QLEVER_ENDPOINT:-http://localhost:7019}"
TOKEN="${QLEVER_ACCESS_TOKEN:?QLEVER_ACCESS_TOKEN nicht gesetzt}"

echo ">> export_relations.rq"

curl -s "$ENDPOINT" -H "Accept: text/tab-separated-values" --data-urlencode "query@export_relations.rq" --data-urlencode "timeout=3600s" --data-urlencode "access-token=$TOKEN" | tail -n +2 | awk -F'\t' '{print $1" "$2" "$3" "$4" ."}' > corr.nq

echo ">> export_aggRelations.rq"

curl -s "$ENDPOINT" -H "Accept: text/turtle" --data-urlencode "query@export_aggRelations.rq" > aggRel.ttl

# Format exported quad-datetypes to prevent ingestion error
sed -E 's#^(<[^>]*> <info:date> )(-?[0-9]{4}-[0-9]{2}-[0-9]{2})( <[^>]*> \.)$#\1"\2"^^<http://www.w3.org/2001/XMLSchema\#date>\3#' corr.nq > corr_fix.nq

rm corr.nq
mv corr_fix.nq corr.nq

mv corr.nq aggRel.ttl ../input_data/export_data/

echo "Moved exported data to marketplace-backend/input data/export_data/"