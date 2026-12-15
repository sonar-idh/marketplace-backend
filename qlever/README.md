# QLever Data Ingestion Workflow

This folder builds the SoNAR QLever index. It combines the source data (GND, K10plus, Kalliope) with
social relations between agents (correspondence, co-authorship, co-editorship) derived from that data.

## Overview

Relations are derived with SPARQL updates in a first index and then loaded into a second, final index:

```mermaid
flowchart TD
    src["input_data/<br/>GND, K10plus, Kalliope"]
    onto["input_data/ontology.ttl"]
    out["input_data/export_data/<br/>relations.nq + aggRel.ttl"]

    subgraph exp["export_index"]
        idx1["qlever index"] --> ins["insert_statements.sh<br/>SPARQL updates: relations, dates, agent data"]
    end

    subgraph full["full_index"]
        idx2["qlever index"]
    end

    src --> idx1
    ins -- export_statements.sh --> out
    src --> idx2
    out --> idx2
    onto --> idx2
```

Both indexes use port 7019, so only one of them can run at a time.

## Directory layout

| Path | Content |
|---|---|
| `export_index/Qleverfile` | Index of the source data, used to run the insert queries |
| `full_index/Qleverfile` | Final index: source data + exported relations + ontology |
| `input_data/gnd_data/` | GND dumps (downloaded, not in git) |
| `input_data/k10plus_data/` | K10plus (BIBFRAME) test data |
| `input_data/kpe_data/` | Kalliope (RiC-O) test data |
| `input_data/export_data/` | Exported relations (generated, not in git) |
| `input_data/ontology.ttl` | SoNAR ontology, loaded into the full index |
| `sparql_queries/` | Insert and export queries and the scripts running them |
| `tests/` | pytest tests for the insert queries (rdflib) |

## Prerequisites

- [qlever CLI](https://github.com/ad-freiburg/qlever-control)
- Access token for SPARQL updates, used by both indexes and both scripts:
  ```bash
  export QLEVER_ACCESS_TOKEN='<TOKEN>'
  ```
- For the tests: Python with `pytest` and `rdflib`

## Workflow

All commands start in `qlever/`.

### 1. Download GND data

```bash
curl --output-dir input_data/gnd_data --create-dirs --remote-name-all -fL \
  https://data.dnb.de/opendata/authorities-gnd-koerperschaft_lds.ttl.gz \
  https://data.dnb.de/opendata/authorities-gnd-person_lds.ttl.gz \
  https://data.dnb.de/opendata/authorities-gnd-sachbegriff_lds.ttl.gz
# This step will probably not be necessary in the future as GND dumps will be archived with Fedora
```

### 2. Build the export index

Stop any running qlever-server first. Old index files are removed because `PERSIST_UPDATES = true`
keeps the results of earlier insert runs.

```bash
cd export_index
find . -mindepth 1 -maxdepth 1 ! -name Qleverfile ! -name Qleverfile-ui.yml -exec rm -rf {} +
qlever index
```

### 3. Insert relations

```bash
cd export_index
qlever start
bash ../sparql_queries/insert_statements.sh
```

The script prints the number of inserted triples per query. See [Insert queries](#insert-queries).

### 4. Export relations

```bash
cd export_index
bash ../sparql_queries/export_statements.sh
```

### 5. Check the export

```bash
grep -c "An error has occurred" input_data/export_data/relations.nq input_data/export_data/aggRel.ttl  # has to be 0
grep -vE '^<[^>]*> <[^>]*> (<|")' input_data/export_data/relations.nq | head  # has to be empty
```

The second check finds objects that are neither an IRI nor a quoted literal, e.g. years exported without
datatype (see [Export](#export)).

### 6. Build and start the full index

```bash
cd export_index && qlever stop && cd ..
cd full_index
find . -mindepth 1 -maxdepth 1 ! -name Qleverfile ! -name Qleverfile-ui.yml -exec rm -rf {} +
qlever index
qlever start
```

## Insert queries

`insert_statements.sh` runs the queries in this order. The order matters: relations are inserted first,
then dates are added only for references that actually have a relation.

| Query | Source | Writes |
|---|---|---|
| `insert_correspondence.rq` | Kalliope letters (`rico:hasAuthor`, `rico:hasAddressee`) | `sonar:hasCorrespondent` |
| `insert_coeditors.rq` | K10plus works, role `edt` | `sonar:hasCoEditor` |
| `insert_coauthors.rq` | K10plus works, role `aut` | `sonar:hasCoAuthor` |
| `insert_dates_Kalliope.rq` | `rico:date` of letters with relations | `sonar:dateYear`, `sonar:dateYearBegin`, `sonar:dateYearEnd` |
| `insert_dates_K10plus.rq` | `bf:date` / `bflc:simpleDate` of works with relations | as above + `sonar:simpleDate` |
| `insert_occupationLabels.rq` | GND occupations of related agents | `sonar:occupationLabels` |
| `insert_lifeDates.rq` | GND birth and death dates of related agents | `sonar:lifeDates` |

Which predicates are social relations (and which are symmetric) is defined in `input_data/ontology.ttl`.

### Data model

Namespace: `sonar:` = `https://data.sbb.spk-berlin.de/sonar/id/` (defined in `input_data/ontology.ttl`).

Each reference (Kalliope letter or K10plus work) gets its own named graph, named after the reference IRI:

```turtle
GRAPH <reference> {
    <gndA> sonar:hasCoAuthor <gndB> .            # relations are written in both directions
    <gndB> sonar:hasCoAuthor <gndA> .
    <reference> a sonar:RelationEvidence ;
        sonar:referenceSource "k10plus" ;          # "kalliope" or "k10plus"
        sonar:dateYear "1983"^^xsd:gYear ;         # or dateYearBegin / dateYearEnd
        sonar:simpleDate "[1983]" .                # K10plus only, if available
}
```

Agent data is written to the default graph: `sonar:Agent` type, `sonar:lifeDates` (`"birth/death"`,
missing values as `"unknown"`) and `sonar:occupationLabels` (separated by `|`).

Only agents with a GND IRI (`https://d-nb.info/gnd/...`) are integrated.

### Dates

Dates are only derived for references with a relation graph (`sonar:referenceSource`) and written into
that graph. Years are typed as `xsd:gYear`. A missing or invalid date leads to no date triple; the
relation itself is kept.

**Kalliope** (`insert_dates_Kalliope.rq`, from `rico:date` = EAD `unitdate/@normal`):

| Input | Result |
|---|---|
| `YYYY`, `YYYY-MM`, `YYYY-MM-DD`, `YYYYMM`, `YYYYMMDD` | `dateYear` |
| `<date>/<date>` (any of the formats above) | `dateYearBegin` / `dateYearEnd` |
| year `0000`, month > 12, day > 31, other formats | no date; for ranges if one side is invalid |
| range with begin year after end year (e.g. `1931/1930`) | no date |

**K10plus** (`insert_dates_K10plus.rq`): a work can have several instances with a
`bf:Publication` each. Exactly one date per work is chosen:

- Only `bf:date` (EDTF) is normalized. Supported: `1983`, `1885/1898`, `1870/9999`, `18XX/XXXX`, `1885/..`
  - `9999`, `XXXX` and `..` as end mean an open end (no `dateYearEnd`)
  - `18XX` as begin is resolved to `1800`
  - ranges with begin after end count as invalid
- The earliest date wins (single year or range begin).
- `bflc:simpleDate` is free text. It is never normalized and only taken from the same publication as the
  chosen date. If no work instance has a valid `bf:date`, only a `simpleDate` is written (alphabetically
  first one if there are several).

Technically, the query builds a fixed-length string key per publication and selects it with `MIN()`, so
that year, begin, end and simpleDate always come from the same publication.

## Export

`export_statements.sh` writes two files to `input_data/export_data/`:

- `relations.nq`: all relation and date quads from the named graphs (`export_relations.rq`, exported as TSV and
  converted to N-Quads with `awk`)
- `aggRel.ttl`: `sonar:lifeDates` and `sonar:occupationLabels` (`export_aggRelations.rq`)

If QLever exports years without datatype (`... dateYear> 1930 <g> .`, invalid N-Quads), a `sed` step
restores `"1930"^^xsd:gYear`. Already typed literals are not changed.

## Tests

```bash
pytest
```

The tests run the insert queries with rdflib on small test datasets (`tests/conftest.py`), in the same
order as `insert_statements.sh`. They do not need a running QLever. Behavior can still differ slightly
from QLever, so check results on the export index after larger changes.

| Test file | Covers |
|---|---|
| `test_correspondence_construction.py` | Kalliope relations, types and dates |
| `test_date_parsing.py` | Kalliope date formats |
| `test_k10plus_relations.py` | Co-author/co-editor relations and K10plus date selection |

## Changing the data model

Predicates are used in several places: insert queries, export queries, `ontology.ttl`, tests and the
applications querying the full index. Before renaming or adding a predicate:

1. Find all usages: `grep -rn "<predicate>" .`
2. Change all of them in one commit, including `ontology.ttl` and the tests.
3. Run `pytest`.
4. Rebuild the export index (step 2), as `PERSIST_UPDATES` keeps triples with the old predicate.
