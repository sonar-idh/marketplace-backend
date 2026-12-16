from pathlib import Path

import pytest
from rdflib import Dataset

QUERIES = Path(__file__).parent.parent.parent / "sparql_queries"


@pytest.fixture
def ds():
    return Dataset(default_union=True) # Dataset() instead of Graph() to handle default graphs, default_union=True to handle default graph as union of all named graphs (like Qlever)


@pytest.fixture
def run():
    def _run(ds, *rq_files):
        for f in rq_files:
            ds.update((QUERIES / f).read_text())

    return _run
