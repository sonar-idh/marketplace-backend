from functools import cache
from pathlib import Path

import pytest
from rdflib import Dataset
from rdflib.plugins.sparql.processor import prepareUpdate

QUERIES = Path(__file__).parent.parent.parent / "sparql_queries"


@cache
def _prepared(rq_file: str):
    # Parse each query only once per test run
    return prepareUpdate((QUERIES / rq_file).read_text())


@pytest.fixture
def ds():
    return Dataset(default_union=True) # Dataset() instead of Graph() to handle default graphs, default_union=True to handle default graph as union of all named graphs (like Qlever)


@pytest.fixture
def run():
    def _run(ds, *rq_files):
        for f in rq_files:
            ds.update(_prepared(f))

    return _run
