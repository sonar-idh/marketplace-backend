# QLever Data Ingestion Workflow

This folder builds the SoNAR QLever index. It combines the source data (GND, K10plus, Kalliope) with social relations between agents (correspondence, co-authorship, co-editorship) derived from that data.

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
| `run_pipeline.py` | Runs the whole workflow (steps 1–6) in one go, see [Running the pipeline](#running-the-pipeline) |
| `logs/` | Logs of pipeline runs started via SSH (not in git) |
| `sparql_queries/` | Insert and export queries and the scripts running them |
| `tests/unit_tests/` | pytest tests for the insert queries (rdflib, no QLever needed) |
| `tests/integration_tests/` | pytest tests for the whole workflow on a small test QLever instance |

## Prerequisites

- [qlever CLI](https://github.com/ad-freiburg/qlever-control)
- Access token for SPARQL updates, used by both indexes and both scripts:
  ```bash
  export QLEVER_ACCESS_TOKEN='<TOKEN>'
  ```
- For the tests: Python with `pytest` and `rdflib`
- Behind an HTTP proxy: add the own hostname to `no_proxy`, e.g. in `~/.bashrc`:
  ```bash
  export no_proxy="$no_proxy,$(hostname),$(hostname -f)"
  export NO_PROXY="$no_proxy"
  ```
  Before starting, `qlever start` checks `http://<hostname>:<port>`. Without this, the request goes to the proxy, which answers, and `qlever` wrongly reports "server already running".

## Running the pipeline

`run_pipeline.py` runs steps 2–6 of the [workflow](#workflow) in one go, step 1 only with `--download-gnd`. It needs only the system `python3` (standard library, no venv) and the [prerequisites](#prerequisites).

```bash
python3 -u run_pipeline.py                          # steps 2-6
python3 -u run_pipeline.py --download-gnd           # steps 1-6
python3 -u run_pipeline.py --from-step build-full   # continue after a failed run
```

Steps for `--from-step`: `build-export`, `insert`, `export`, `check`, `build-full`.

What the script does in addition to the manual workflow:

- checks the token, the `qlever` CLI and the GND dumps before it starts
- stops a running full index first (same port) and leaves the new full index running at the end
- checks the index logs for parse errors (QLever drops the rest of an input file on a syntax error and still builds the index)
- runs the export check (step 5) and aborts if it fails: missing or empty files, `An error has occurred`, invalid lines in `relations.nq`
- on failure or `SIGTERM`: stops the export index and restarts the previous full index, if it was not rebuilt yet
- allows only one run at a time (lock on `.pipeline.lock`, released automatically when the process ends)
- prints the duration of each step at the end

Exit codes: `0` success, `1` a step failed, `2` precondition not met or another run in progress.

### Starting a run via SSH

Use `start_remote_build.sh` on your local machine. It starts `run_pipeline.py` on the server and streams the log back over SSH:

```bash
./start_remote_build.sh <server>                     
./start_remote_build.sh <server> --download-gnd           # options are passed to run_pipeline.py
REMOTE_DIR=<path>/marketplace-backend/qlever ./start_remote_build.sh <server>
```

- On the server, the run is started with `nohup`. Its output goes to `logs/run_<date>_<time>.log`, and that log is followed in your terminal.
- When the run has finished, the log ends with `=== exit code: N`, and the script exits with the same code (see [exit codes](#running-the-pipeline)).
- Ctrl+C or a dropped connection only stops following the log. The run keeps going.
- `REMOTE_DIR` is the `qlever/` directory on the server, relative to the remote home or absolute. Default: `marketplace-backend/qlever`.

To follow the latest log again, e.g. after the connection dropped (stop with Ctrl+C once `=== exit code` appears):

```bash
ssh <server> 'tail -n +1 -f $(ls -t <path>/marketplace-backend/qlever/logs/*.log | head -1)'
```

`~/.config/sonar/pipeline.env` (`chmod 600`) contains `QLEVER_ACCESS_TOKEN=...` and, behind a proxy, `no_proxy`/`NO_PROXY` (see [Prerequisites](#prerequisites)). It is needed because `ssh <server> '<command>'` starts a non-interactive shell, and most `~/.bashrc` files stop early in that case, so variables set there are missing.

Check whether a run is in progress: `flock -n .pipeline.lock true && echo "no run" || echo "running"`.

## Workflow

The manual steps, as run by `run_pipeline.py`. All commands start in `qlever/`.

### 1. Download GND data

```bash
curl --output-dir input_data/gnd_data --create-dirs --remote-name-all -fL \
  https://data.dnb.de/opendata/authorities-gnd-koerperschaft_lds.ttl.gz \
  https://data.dnb.de/opendata/authorities-gnd-person_lds.ttl.gz \
  https://data.dnb.de/opendata/authorities-gnd-sachbegriff_lds.ttl.gz
# This step will probably not be necessary in the future as GND dumps will be archived with Fedora
```

### 2. Build the export index

Stop any running qlever-server first. Old index files are removed because `PERSIST_UPDATES = true` keeps the results of earlier insert runs.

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

The script prints the number of inserted triples per query (per operation, if a query has several). See [Insert queries](#insert-queries).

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

The second check finds objects that are neither an IRI nor a quoted literal, e.g. years exported without datatype (see [Export](#export)).

### 6. Build and start the full index

```bash
cd export_index && qlever stop && cd ..
cd full_index
find . -mindepth 1 -maxdepth 1 ! -name Qleverfile ! -name Qleverfile-ui.yml -exec rm -rf {} +
qlever index
qlever start
```

## Insert queries

`insert_statements.sh` runs the queries in this order. The order matters: relations are inserted first, then dates are added only for references that actually have a relation.

| Query | Source | Writes |
|---|---|---|
| `insert_correspondence.rq` | Kalliope letters (`rico:hasAuthor`, `rico:hasAddressee`) | `sonar:hasCorrespondent` |
| `insert_coeditors.rq` | K10plus works, role `edt` | `sonar:hasCoEditor` |
| `insert_coauthors.rq` | K10plus works, role `aut` | `sonar:hasCoAuthor` |
| `insert_dates_Kalliope.rq` | `rico:date` of letters with relations | `sonar:dateYear`, `sonar:dateYearBegin`, `sonar:dateYearEnd` |
| `insert_dates_K10plus.rq` | `bf:date` / `bflc:simpleDate` of works with relations | as above + `sonar:simpleDate` |
| `insert_occupationLabels.rq` | GND occupations of related agents | `sonar:occupationLabels` |
| `insert_lifeDates.rq` | GND birth and death dates (persons) or establishment and termination dates (corporate bodies) of related agents | `sonar:lifeDates` |

Which predicates are social relations (and which are symmetric) is defined in `input_data/ontology.ttl`.

QLever is stricter than rdflib with `REGEX` filters: no lookaheads like `(?!...)` (QLever uses RE2) and no escapes like `\d` (use `[0-9]`). The unit tests do not catch this, the integration tests do.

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

Agent data is written to the default graph, at most one value per agent and property:

- `sonar:Agent` type: set by the relation queries for every agent with a relation. The agent data queries select agents by this type.
- `sonar:lifeDates`: `"begin/end"`, a missing side as `"unknown"` (e.g. `"1850-01-01/unknown"`). No triple if both are missing. With several GND values, the (string) smallest one is taken.
  - persons: `gndo:dateOfBirth` / `gndo:dateOfDeath`, usually `YYYY-MM-DD`
  - corporate bodies: `gndo:dateOfEstablishment` / `gndo:dateOfTermination`, taken over unchanged as free text (e.g. `"01.10.1993/unknown"`, `"1696/1945"`). The format therefore differs from persons.
- `sonar:occupationLabels`: preferred names of the GND occupations, separated by `|`, in no defined order. No triple without occupations (corporate bodies have none).

Both agent data queries first delete their values from earlier runs (`DELETE WHERE ... ;` before the `INSERT`), so `insert_statements.sh` prints two results for them: deleted, then inserted triples.

Only agents with a GND IRI (`https://d-nb.info/gnd/...`) are integrated: persons and corporate bodies alike. Both are only typed as `sonar:Agent`; to tell them apart, use the GND types in the full index (`gndo:DifferentiatedPerson`, `gndo:CorporateBody` and its subclasses such as `gndo:Company`).

Self-relations are only created for Kalliope: a letter from a person to themselves gives `<gndA> sonar:hasCorrespondent <gndA>`. For K10plus they are currently excluded: a work listing the same person in two different contributions with the same role gives no `hasCoAuthor` / `hasCoEditor` relation of that person to themselves.

### Dates

Dates are only derived for references with a relation graph (`sonar:referenceSource`) and written into that graph. Years are typed as `xsd:gYear`. A missing or invalid date leads to no date triple; the relation itself is kept.

**Kalliope** (`insert_dates_Kalliope.rq`, from `rico:date` = EAD `unitdate/@normal`):

| Input | Result |
|---|---|
| `YYYY`, `YYYY-MM`, `YYYY-MM-DD`, `YYYYMM`, `YYYYMMDD` | `dateYear` |
| `<date>/<date>` (any of the formats above) | `dateYearBegin` / `dateYearEnd` |
| year `0000`, month > 12, day > 31, other formats | no date; for ranges if one side is invalid |
| range with begin year after end year (e.g. `1931/1930`) | no date |

**K10plus** (`insert_dates_K10plus.rq`): a work can have several instances with a `bf:Publication` each. Exactly one date per work is chosen:

- Only `bf:date` (EDTF) is normalized. Supported: `1983`, `1885/1898`, `1870/9999`, `18XX/XXXX`, `1885/..`
  - `9999`, `XXXX` and `..` as end mean an open end (no `dateYearEnd`)
  - `18XX` as begin is resolved to `1800`
  - ranges with begin after end count as invalid
- The earliest date wins (single year or range begin).
- `bflc:simpleDate` is free text. It is never normalized and only taken from the same publication as the chosen date. If no work instance has a valid `bf:date`, only a `simpleDate` is written (alphabetically first one if there are several).

Technically, the query builds a fixed-length string key per publication and selects it with `MIN()`, so that year, begin, end and simpleDate always come from the same publication.

## Export

`export_statements.sh` writes two files to `input_data/export_data/` (another directory can be set with `EXPORT_DIR`, used by the integration tests):

- `relations.nq`: content of the named graphs: relation, date and `sonar:RelationEvidence` type quads (`export_relations.rq`, exported as TSV and converted to N-Quads with `awk`)
- `aggRel.ttl`: derived agent data in the default graph: `sonar:Agent` type, `sonar:lifeDates` and `sonar:occupationLabels` (`export_aggRelations.rq`)

If QLever exports years without datatype (`... dateYear> 1930 <g> .`, invalid N-Quads), a `sed` step restores `"1930"^^xsd:gYear`. Already typed literals are not changed.

## Tests

```bash
pytest                 # unit tests only (fast, no QLever needed)
pytest -m integration  # integration tests (builds test indexes, needs the qlever CLI)
```

Integration tests are marked with `integration` and skipped by default (`pytest.ini`). Run both before merging changes to queries or scripts.

### Unit tests (`tests/unit_tests/`)

The unit tests run the insert queries with rdflib on small test datasets defined in the test files, in the same order as `insert_statements.sh`. They do not need QLever, but rdflib accepts some things QLever does not (see [Insert queries](#insert-queries)).

| Test file | Covers |
|---|---|
| `test_kalliope_relations.py` | Correspondence relations and Kalliope date formats |
| `test_k10plus_relations.py` | Co-author/co-editor relations and K10plus date selection |
| `test_agent_data.py` | Life dates and occupation labels of agents |

### Integration tests (`tests/integration_tests/`)

The fixture in `conftest.py` runs the whole workflow (steps 2–6) once per test run on the test data in `test_data/`:

1. Build `export_index/`, start it, run `insert_statements.sh` and `export_statements.sh` (export to `tests/integration_tests/export_data/`)
2. Build `full_index/` from the test data, the export and `input_data/ontology.ttl`, start it
3. Run the tests as SPARQL queries against the full index (`test_pipeline.py`), then stop the server

The test indexes use port 7029 and the access token `test-token`, so they do not conflict with a running index on port 7019 and need no `QLEVER_ACCESS_TOKEN`. Generated files are not in git.

The `Qleverfile`s in `export_index/` and `full_index/` are copies of the real ones. They differ only in input files, port, access token and memory: when changing the real `Qleverfile`s, change the copies too.
New test files have to set `pytestmark = pytest.mark.integration`.

## Changing the data model

Predicates are used in several places: insert queries, export queries, `ontology.ttl`, tests and the applications querying the full index. Before renaming or adding a predicate:

1. Find all usages: `grep -rn "<predicate>" .`
2. Change all of them in one commit, including `ontology.ttl` and the tests.
3. Run `pytest` and `pytest -m integration`.
4. Rebuild the export index (step 2), as `PERSIST_UPDATES` keeps triples with the old predicate.
