import subprocess
import os
from pathlib import Path

import pytest
import rdflib
from rdflib import RDF, Literal, Namespace

HERE = Path(__file__).parent
STYLESHEET = HERE.parent / "ead2rico_main.xsl"
TEST_XML_PATH = HERE.parent / "ead_DE-1_5364_test.xml"
SNIPPET_XML_PATH = HERE / "ead_test_snippet.xml"
SAXON_HE_JAR = Path(os.getenv("SAXON_HE_JAR", "/usr/share/java/Saxon-HE.jar"))

RICO = Namespace("https://www.ica.org/standards/RiC/ontology#")
KPE = Namespace("https://kalliope-verbund.info/")
GND = Namespace("https://d-nb.info/gnd/")

TEST_BESTAND = KPE["DE-611-BF-5364"]


def run_transform(source=TEST_XML_PATH, **params) -> str:
    """Run XSL transformation for EAD testdata with saxon."""
    args = [
        "java",
        "-cp",
        str(SAXON_HE_JAR),
        "net.sf.saxon.Transform",
        f"-s:{source}",
        f"-xsl:{STYLESHEET}",
    ]
    args += [f"{k}={v}" for k, v in params.items()]
    result = subprocess.run(
        args, capture_output=True, text=True, cwd=STYLESHEET.parent, check=False
    )
    if result.returncode != 0:
        pytest.fail(f"Saxon failed:\n{result.stderr}")
    return result.stdout


def parse_turtle(ttl: str) -> rdflib.Graph:
    """Parse turtle relations with rdflib."""
    g = rdflib.Graph()
    try:
        g.parse(data=ttl, format="turtle")
    except Exception as e:  # noqa
        pytest.fail(f"Output is not valid Turtle: {e}\n{ttl}")
    return g


@pytest.fixture(scope="module")
def transform_snippet() -> rdflib.Graph:
    """Singular transformation run over static snippet file (ead_test_snippet.xml) to cover cases like missing genreform='Brief' or escaping."""
    return parse_turtle(run_transform(source=SNIPPET_XML_PATH))


@pytest.fixture(scope="module")
def graph() -> rdflib.Graph:
    """Singular transformation run over test data. Results are used by every test case in this file."""
    return parse_turtle(run_transform())


# ============ Validity ============


def test_transform_produces_valid_turtle(graph):
    assert len(graph) > 0, "Parsed graph is empty"


# ============ Records (Verzeichnungseinheiten) ============


def test_record_count_matches_brief_count(graph):
    # All 39 <c>-elements tagged with genreform='Brief' are transformed to rico:Record.
    records = set(graph.subjects(RDF.type, RICO.Record))
    assert len(records) == 39


def test_record_author_and_addressee(graph):
    # Author and addressee of test record are captured.
    record = KPE["DE-611-HS-3695945"]  # Letter Schönberg -> Alban Berg
    assert (record, RICO.hasAuthor, GND["118610023"]) in graph
    assert (record, RICO.hasAddressee, GND["118509322"]) in graph


def test_record_addressee_without_gnd_reference_is_omitted(graph):
    # Addressee without GND reference is not captured.
    record = KPE[
        "DE-611-HS-3685983"
    ]  # Addressee "Unbekannt" with source='KPE', no GND-authfilenumber
    assert graph.value(record, RICO.hasAddressee) is None


def test_record_normalized_creation_date(graph):
    # Normalized date value is captured.
    record = KPE["DE-611-HS-3695945"]  # normal="19300809"
    assert graph.value(record, RICO.date) == Literal("19300809")


def test_record_expressed_creation_date(graph):
    # Expressed date value is captured.
    record = KPE["DE-611-HS-3695945"]
    assert graph.value(record, RICO.expressedDate) == Literal("09.08.1930")


# ============ Test cases based on EAD snippets (ead_test_snippet.xml) ============


def test_c_without_brief_genreform_produces_no_record(transform_snippet):
    # <c>-element without genreform='Brief' does not produce a rico:Record.
    assert (KPE["TEST-C-NOBRIEF"], RDF.type, RICO.Record) not in transform_snippet


def test_corpname_adressee(transform_snippet):
    # Coporate body is captured as addressee.
    record = KPE["TEST-C-CORPNAME-ADRESSEE"]
    assert (record, RICO.hasAddressee, GND["2007744-0"]) in transform_snippet


def test_malformed_gnd_numbers_are_reconstructed(transform_snippet):
    # GND-Nummer-Angaben, die mehr als nur die reine Nummer enthalten, werden auf diese zurueckgefuehrt
    record = KPE["TEST-C-MALFORMED-GND-NUMBER-REPAIRED"]
    assert (record, RICO.hasAuthor, GND["118610023"]) in transform_snippet
    assert (record, RICO.hasAuthor, GND["4021477-1"]) in transform_snippet


def test_only_first_unitdate_is_extracted(transform_snippet):
    # Only the first given creation date is extracted if multiple options are provided.
    record = KPE["TEST-C-SINGLE-DATE-EXTRACTED"]
    expected = {Literal("19300809")}
    assert set(transform_snippet.objects(record, RICO.date)) == expected
