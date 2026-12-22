import re
import unicodedata  # for the umlaut splitting
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from sonar_api.config import CORS_ORIGINS
from sonar_api.qlever import run_query

IRI = re.compile(r'[a-z][a-z0-9+.-]*:[^\s<>"{}|\\^`]+', re.IGNORECASE)


def escape_sparql_string(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def source_condition(source: str) -> str:
    if IRI.fullmatch(source):
        return f"VALUES ?source {{<{source}>}}"
    else:
        raise HTTPException(status_code=422, detail="source must be a full ID")


def options_condition(variable: str, text: str) -> str:
    values = []
    for value in text.split(","):
        value = value.strip()
        if value == "":
            continue
        safe = escape_sparql_string(value)
        values.append(f'"{safe}"')
    if values == []:
        return ""
    joined = ", ".join(values)
    return f"FILTER(?{variable} IN ({joined}))"


def iri_options_condition(variable: str, text: str) -> str:
    values = []
    for value in text.split(","):
        value = value.strip()
        if value == "":
            continue
        if not IRI.fullmatch(value):
            raise HTTPException(
                status_code=422,
                detail=f'"{value}" is not a valid {variable}. Please check your input.',
            )
        values.append(f"<{value}>")
    if values == []:
        return ""
    joined = ", ".join(values)
    return f"FILTER(?{variable} IN ({joined}))"


# For now professions are in German, umlauts (stored as "a..") should be
# ignored / split to find, for example, both Arzt and Ärztin
def fold_umlauts(text: str) -> str:
    split = unicodedata.normalize("NFD", text)
    without_dots = split.replace("\u0308", "")
    return without_dots.lower()


def contains_condition(variable: str, text: str) -> str:
    parts = []
    for value in text.split(","):
        value = value.strip()
        if value == "":
            continue
        safe = escape_sparql_string(fold_umlauts(value))
        folded = f'REPLACE(LCASE(?{variable}), "\u0308", "")'
        parts.append(f'CONTAINS({folded}, "{safe}")')
    if parts == []:
        return ""
    joined = "||".join(parts)
    return f"FILTER({joined})"


def words_condition(variable: str, text: str) -> str:
    parts = []
    for word in name_words(fold_umlauts(text)):
        parts.append(f'CONTAINS(REPLACE(LCASE(?{variable}), "\u0308", ""), "{word}")')
    if parts == []:
        return ""
    joined = " && ".join(parts)
    return f"FILTER({joined})"


def ends_with_id_condition(variable: str, text: str) -> str:
    parts = []
    for value in text.split(","):
        value = value.strip()
        if value == "":
            continue
        short_id = value.split("/")[-1]
        safe = escape_sparql_string(short_id)
        parts.append(f'STRENDS(STR(?{variable}), "/{safe}")')
    if parts == []:
        return ""
    joined = " || ".join(parts)
    return f"FILTER({joined})"


def year_range_condition(year_from: int | None, year_to: int | None) -> str:
    checks = []
    if year_to is not None:
        checks.append(f'?yearBegin <= "{year_to:04d}"^^xsd:gYear')
    if year_from is not None:
        checks.append(f'(!BOUND(?yearEnd) || ?yearEnd >= "{year_from:04d}"^^xsd:gYear)')
    if checks == []:
        return ""
    joined = " && ".join(checks)
    return f"FILTER(!BOUND(?yearBegin) || ({joined}))"


def column_options(options_query: str, column: str) -> dict:
    answer = run_query(
        "SELECT DISTINCT ?"
        + column
        + " WHERE { "
        + options_query
        + " } ORDER BY ?"
        + column
    )
    return answer


def name_words(name: str) -> list[str]:
    words = []
    for word in re.split(r"[\s,-]+", name.lower()):
        if word == "":
            continue
        words.append(escape_sparql_string(word))
    return words


def relation_filters(
    source: str | None = Query(None),
    source_occupations: str | None = Query(None, alias="sourceOccupations"),
    target: str | None = Query(None),
    target_labels: str | None = Query(None, alias="targetLabels"),
    target_occupations: str | None = Query(None, alias="targetOccupations"),
    relation: str | None = Query(None),
    reference: str | None = Query(None),
    reference_date_from: int | None = Query(None, alias="referenceDateFrom"),
    reference_date_to: int | None = Query(None, alias="referenceDateTo"),
    reference_source: str | None = Query(None, alias="referenceSource"),
) -> tuple[dict[str, str], bool]:
    filters = {}
    has_filter = False
    if source is not None:
        filters["source"] = source_condition(source)
        has_filter = True
    if source_occupations is not None:
        filters["sourceOccupations"] = contains_condition(
            "sourceOccupations", source_occupations
        )
        has_filter = True
    if target is not None:
        filters["target"] = ends_with_id_condition("target", target)
        has_filter = True
    if target_labels is not None:
        filters["targetLabels"] = words_condition("targetLabels", target_labels)
        has_filter = True
    if target_occupations is not None:
        filters["targetOccupations"] = contains_condition(
            "targetOccupations", target_occupations
        )
        has_filter = True
    if relation is not None:
        filters["relation"] = iri_options_condition("relation", relation)
        has_filter = True
    if reference is not None:
        filters["reference"] = iri_options_condition("reference", reference)
        has_filter = True
    filters["referenceDate"] = year_range_condition(
        reference_date_from, reference_date_to
    )
    if reference_date_from is not None or reference_date_to is not None:
        has_filter = True
    if reference_source is not None:
        filters["referenceSource"] = options_condition(
            "referenceSource", reference_source
        )
        has_filter = True
    return filters, has_filter


RELATIONS_QUERY = """
SELECT ?source ?sourceLabels ?sourceLifeDates ?sourceOccupations
        ?target ?targetLabels ?targetLifeDates ?targetOccupations
        ?relation ?reference ?yearBegin ?yearEnd ?simpleDate ?referenceSource 
WHERE {
    GRAPH ?reference {
        STARTING_POINTS
        ?source ?relation ?target
    }
    OPTIONAL {GRAPH ?reference {?reference sonar:referenceSource ?referenceSource}}
    OPTIONAL {GRAPH ?reference {?reference sonar:dateYear ?dateYear}}
    OPTIONAL {GRAPH ?reference {?reference sonar:dateYearBegin ?dateYearBegin}}
    OPTIONAL {GRAPH ?reference {?reference sonar:dateYearEnd ?dateYearEnd}}
    OPTIONAL {GRAPH ?reference {?reference sonar:simpleDate ?simpleDate}}
    BIND (COALESCE(?dateYearBegin, ?dateYear) AS ?yearBegin)
    BIND (COALESCE(?dateYearEnd, ?dateYear) AS ?yearEnd)
    ?relation a sonar:SocialRelation .
    OPTIONAL {?source <https://d-nb.info/standards/elementset/gnd#preferredNameForThePerson>|<https://d-nb.info/standards/elementset/gnd#preferredNameForTheCorporateBody> ?sourceLabels}
    OPTIONAL {?source sonar:lifeDates ?sourceLifeDates}
    OPTIONAL {?source sonar:occupationLabels ?sourceOccupations}
    OPTIONAL {?target <https://d-nb.info/standards/elementset/gnd#preferredNameForThePerson>|<https://d-nb.info/standards/elementset/gnd#preferredNameForTheCorporateBody> ?targetLabels}
    OPTIONAL {?target sonar:lifeDates ?targetLifeDates}
    OPTIONAL {?target sonar:occupationLabels ?targetOccupations}
    FILTERS
}
"""


def build_relations_query(filters: dict[str, str], leave_out: str | None = None) -> str:
    starting_points = []
    checks = []
    for name, piece in filters.items():
        if name != leave_out:
            if piece.startswith("VALUES"):
                starting_points.append(piece)
            else:
                checks.append(piece)
    query = RELATIONS_QUERY.replace("STARTING_POINTS", "\n".join(starting_points))
    return query.replace("FILTERS", "\n".join(checks))


AGENTS_QUERY = """
SELECT ?id ?labels ?lifeDates ?occupations
       (MAX(IF(?matched = ?labels, 1, 0)) AS ?byMainName)
       (GROUP_CONCAT(DISTINCT ?matched; SEPARATOR="|") AS ?matchedNames)
WHERE {
    NAME_CONDITION
    ?id <https://d-nb.info/standards/elementset/gnd#preferredNameForThePerson>|<https://d-nb.info/standards/elementset/gnd#preferredNameForTheCorporateBody>|<https://d-nb.info/standards/elementset/gnd#variantNameForThePerson>|<https://d-nb.info/standards/elementset/gnd#variantNameForTheCorporateBody> ?matched .
    ?id <https://d-nb.info/standards/elementset/gnd#preferredNameForThePerson>|<https://d-nb.info/standards/elementset/gnd#preferredNameForTheCorporateBody> ?labels .
    ?id a sonar:Agent .
    OPTIONAL {?id sonar:lifeDates ?lifeDates}
    OPTIONAL {?id sonar:occupationLabels ?occupations}
}
GROUP BY ?id ?labels ?lifeDates ?occupations
ORDER BY DESC(STARTS_CONDITION) ?labels
LIMIT 50
"""

EMPTY_AGENTS_ANSWER = {
    "head": {
        "vars": [
            "id",
            "labels",
            "lifeDates",
            "occupations",
            "byMainName",
            "matchedNames",
        ]
    },
    "results": {"bindings": []},
}

MIN_NAME_LENGTH = 3

app = FastAPI(title="SoNAR API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/relations")
def relations(
    filter_result: Annotated[tuple[dict[str, str], bool], Depends(relation_filters)],
    # pages start at 1; ge=1 rejects page=0
    page: int = Query(1, ge=1),
    page_size: int | None = Query(None, ge=1),
):
    filters, has_filter = filter_result
    if not has_filter:
        raise HTTPException(status_code=422, detail="Please set at least one filter.")
    query = build_relations_query(filters)
    count_query = "SELECT (COUNT(*) AS ?total) WHERE {{" + query + "}}"
    # sort only for the rows; the count doesn't need it
    query = query + "\nORDER BY ?yearBegin ?reference ?relation ?target"
    if page_size is not None:
        offset = (page - 1) * page_size
        query = query + f"\nLIMIT {page_size}\nOFFSET {offset}"
    answer = run_query(query)
    count_answer = run_query(count_query)

    options = {
        "referenceSource": column_options(
            build_relations_query(filters, leave_out="referenceSource"),
            "referenceSource",
        ),
        "relation": column_options(
            build_relations_query(filters, leave_out="relation"), "relation"
        ),
    }

    return {"total": count_answer, "options": options, "rows": answer}


@app.get("/agents")
def agents(name: str):
    words = name_words(name)
    if len(name.strip()) < MIN_NAME_LENGTH or words == []:
        return EMPTY_AGENTS_ANSWER
    search_words = []
    for word in words:
        search_words.append(word + "*")
    search_text = " ".join(search_words)
    name_condition = (
        f'?t <http://qlever.cs.uni-freiburg.de/builtin-functions/contains-word> "{search_text}" .\n'
        "?t <http://qlever.cs.uni-freiburg.de/builtin-functions/contains-entity> ?matched ."
    )
    query = AGENTS_QUERY.replace("NAME_CONDITION", name_condition)
    starts_checks = []
    for word in words:
        starts_checks.append(f'STRSTARTS(LCASE(?labels), "{word}")')
    query = query.replace("STARTS_CONDITION", " || ".join(starts_checks))
    answer = run_query(query)
    return answer


@app.get("/network")
def network(
    filter_result: Annotated[tuple[dict[str, str], bool], Depends(relation_filters)],
):
    filters, has_filter = filter_result
    if not has_filter:
        raise HTTPException(status_code=422, detail="Please set at least one filter.")
    query = build_relations_query(filters)
    network_query = (
        "SELECT ?source ?sourceLabels ?sourceLifeDates "
        "?target ?targetLabels ?targetLifeDates "
        "?relation (COUNT(DISTINCT ?reference) AS ?count) "
        "WHERE { { " + query + " } } "
        "GROUP BY ?source ?sourceLabels ?sourceLifeDates "
        "?target ?targetLabels ?targetLifeDates ?relation"
    )
    return run_query(network_query)
