#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

ENDPOINT="${QLEVER_ENDPOINT:-http://localhost:7019}"
TOKEN="${QLEVER_ACCESS_TOKEN:?QLEVER_ACCESS_TOKEN nicht gesetzt}"

echo ">> export_relations.rq"

curl -s "$ENDPOINT" -H "Accept: text/tab-separated-values" --data-urlencode "query@export_relations.rq" --data-urlencode "timeout=3600s" --data-urlencode "access-token=$TOKEN" | tail -n +2 | awk -F'\t' '{print $1" "$2" "$3" "$4" ."}' > corr.nq

echo ">> export_aggRelations.rq"

curl -s "$ENDPOINT" -H "Accept: text/turtle" --data-urlencode "query@export_aggRelations.rq" > aggRel.ttl

# Restore the xsd:gYear datatype if QLever exports the year as a bare value (e.g. ... dateYear> 1930 <g> .), which is not valid N-Quads. Already typed literals ("1930"^^<...>) are not matched and stay unchanged.
sed -E 's#^(<[^>]*> <https://data\.sbb\.spk-berlin\.de/sonar/id/dateYear(Begin|End)?> )(-?[0-9]{4})( <[^>]*> \.)$#\1"\3"^^<http://www.w3.org/2001/XMLSchema\#gYear>\4#' corr.nq > corr_fix.nq

rm corr.nq
mv corr_fix.nq corr.nq

mv corr.nq aggRel.ttl ../input_data/export_data/

echo "Moved exported data to marketplace-backend/input data/export_data/"