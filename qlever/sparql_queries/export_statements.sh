#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

ENDPOINT="${QLEVER_ENDPOINT:-http://localhost:7019}"
TOKEN="${QLEVER_ACCESS_TOKEN:?QLEVER_ACCESS_TOKEN nicht gesetzt}"

echo ">> export_relations.rq"

curl -s "$ENDPOINT" -H "Accept: text/tab-separated-values" --data-urlencode "query@export_relations.rq" --data-urlencode "timeout=3600s" --data-urlencode "access-token=$TOKEN" | tail -n +2 | awk -F'\t' '{print $1" "$2" "$3" "$4" ."}' > relations.nq

echo ">> export_aggRelations.rq"

curl -s "$ENDPOINT" -H "Accept: text/turtle" --data-urlencode "query@export_aggRelations.rq" --data-urlencode "timeout=3600s" --data-urlencode "access-token=$TOKEN" > aggRel.ttl

# Restore the xsd:gYear datatype if QLever exports the year as a bare value (e.g. ... dateYear> 1930 <g> .), which is not valid N-Quads. Already typed literals ("1930"^^<...>) are not matched and stay unchanged.
sed -E 's#^(<[^>]*> <https://data\.sbb\.spk-berlin\.de/sonar/id/dateYear(Begin|End)?> )(-?[0-9]{4})( <[^>]*> \.)$#\1"\3"^^<http://www.w3.org/2001/XMLSchema\#gYear>\4#' relations.nq > relations_fix.nq

rm relations.nq
mv relations_fix.nq relations.nq

EXPORT_DIR="${EXPORT_DIR:-../input_data/export_data}"
mkdir -p "$EXPORT_DIR"
mv relations.nq aggRel.ttl "$EXPORT_DIR"/

echo "Moved exported data to ${EXPORT_DIR}"