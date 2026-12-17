import os, shutil, subprocess, json, urllib.parse, urllib.request
from pathlib import Path
import pytest

HERE = Path(__file__).parent
SCRIPTS = HERE.parent.parent / "sparql_queries"
ENDPOINT = "http://localhost:7029"
ENV = {**os.environ, "QLEVER_ENDPOINT": ENDPOINT,
       "QLEVER_ACCESS_TOKEN": "test-token",
       "EXPORT_DIR": str(HERE / "export_data")}

def _rebuild_index(d: Path): # Delete existing index files
    for p in d.iterdir():
        if p.name != "Qleverfile":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    subprocess.run(["qlever", "index"], cwd=d, check=True)
    _check_index_log(d)


def _check_index_log(d: Path):
    # On a syntax error QLever drops the rest of the input file, logs it only as INFO ("Parsing of line has Failed") and still builds the index. So the log is checked here.
    for log in d.glob("*.index-log.txt"):
        lines = log.read_text().splitlines()
        for i, line in enumerate(lines):
            if "Parsing of line has Failed" in line:
                context = "\n".join(lines[i : i + 3])
                pytest.fail(f"QLever could not parse the input of {d.name} ({log.name}):\n{context}")

# Fixture mimics the SoNAR QLever indexing workflow 

@pytest.fixture(scope="session")
def sparql():
    if not shutil.which("qlever"):
        pytest.skip("qlever not installed")
    exp, full = HERE / "export_index", HERE / "full_index"

    _rebuild_index(exp)
    subprocess.run(["qlever", "start"], cwd=exp, check=True)
    try:
        subprocess.run(["bash", SCRIPTS / "insert_statements.sh"], env=ENV, check=True)
        subprocess.run(["bash", SCRIPTS / "export_statements.sh"], env=ENV, check=True)
    finally:
        subprocess.run(["qlever", "stop"], cwd=exp)

    _rebuild_index(full)
    subprocess.run(["qlever", "start"], cwd=full, check=True)

    def query(q: str) -> list[dict]:
        data = urllib.parse.urlencode({"query": q}).encode()
        req = urllib.request.Request(ENDPOINT, data,
              {"Accept": "application/sparql-results+json"})
        return json.load(urllib.request.urlopen(req))["results"]["bindings"]

    yield query
    subprocess.run(["qlever", "stop"], cwd=full)