import pytest
from rdflib import RDF, BNode, Literal, Namespace, URIRef

XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
RICO = Namespace("https://www.ica.org/standards/RiC/ontology#")
GNDO = Namespace("https://d-nb.info/standards/elementset/gnd#")
SONAR = Namespace("https://data.sbb.spk-berlin.de/sonar/id/")

GND_A = URIRef("https://d-nb.info/gnd/A")
GND_B = URIRef("https://d-nb.info/gnd/B")
GND_C = URIRef("https://d-nb.info/gnd/C")  # agent without relation

LETTER = URIRef("https://kalliope-verbund.info/letter")  # Dummy-Record

# Same order as in insert_statements.sh: relations first, then agent data
QUERIES = ("insert_correspondence.rq", "insert_occupationLabels.rq", "insert_lifeDates.rq")


def add_relation(ds):
    """Letter from A to B, so that A and B become sonar:Agent."""
    ds.add((LETTER, RICO.hasAuthor, GND_A))
    ds.add((LETTER, RICO.hasAddressee, GND_B))


def add_life_dates(ds, agent, births=(), deaths=()):
    for b in births:
        ds.add((agent, GNDO.dateOfBirth, Literal(b, datatype=XSD.date)))
    for d in deaths:
        ds.add((agent, GNDO.dateOfDeath, Literal(d, datatype=XSD.date)))


def add_occupations(ds, agent, labels):
    """Occupations as in the GND: rdf:Seq blank node with subject headings."""
    seq = BNode()
    ds.add((agent, GNDO.professionOrOccupation, seq))
    ds.add((seq, RDF.type, RDF.Seq))
    for i, label in enumerate(labels, start=1):
        occ = URIRef(f"https://d-nb.info/gnd/occupation-{label}")
        ds.add((seq, RDF[f"_{i}"], occ))
        ds.add((occ, GNDO.preferredNameForTheSubjectHeading, Literal(label)))


def values(ds, agent, predicate):
    return {str(o) for o in ds.objects(agent, predicate)}


# --- Life dates ------------------------------------------------------------


@pytest.mark.parametrize(
    "births, deaths, expected",
    [
        (["1850-01-01"], ["1900-12-31"], "1850-01-01/1900-12-31"),
        (["1850-01-01"], [], "1850-01-01/unknown"),
        ([], ["1900-12-31"], "unknown/1900-12-31"),
        # several values: the smallest one is taken
        (["1850-01-01", "1851-02-02"], ["1900-12-31", "1899-01-01"], "1850-01-01/1899-01-01"),
    ],
)
def test_life_dates(ds, run, births, deaths, expected):
    add_relation(ds)
    add_life_dates(ds, GND_A, births, deaths)
    run(ds, *QUERIES)
    assert values(ds, GND_A, SONAR.lifeDates) == {expected}


@pytest.mark.parametrize(
    "establishment, termination, expected",
    [
        # GND corporate bodies have plain strings in different formats, taken over unchanged
        ("01.10.1993", None, "01.10.1993/unknown"),
        ("1696", "1945", "1696/1945"),
        (None, "1945", "unknown/1945"),
    ],
)
def test_life_dates_corporate_body(ds, run, establishment, termination, expected):
    add_relation(ds)
    if establishment:
        ds.add((GND_A, GNDO.dateOfEstablishment, Literal(establishment)))
    if termination:
        ds.add((GND_A, GNDO.dateOfTermination, Literal(termination)))
    run(ds, *QUERIES)
    assert values(ds, GND_A, SONAR.lifeDates) == {expected}


def test_no_life_dates_without_dates(ds, run):
    add_relation(ds)
    run(ds, *QUERIES)
    assert values(ds, GND_A, SONAR.lifeDates) == set()


def test_no_life_dates_without_relation(ds, run):
    add_relation(ds)
    add_life_dates(ds, GND_C, ["1850-01-01"], ["1900-12-31"])
    run(ds, *QUERIES)
    assert values(ds, GND_C, SONAR.lifeDates) == set()


# --- Occupations -----------------------------------------------------------


def test_occupation_labels(ds, run):
    add_relation(ds)
    add_occupations(ds, GND_A, ["Komponist", "Dirigent"])
    run(ds, *QUERIES)
    (labels,) = values(ds, GND_A, SONAR.occupationLabels)
    assert set(labels.split("|")) == {"Komponist", "Dirigent"}  # order is not defined


def test_no_occupation_labels_without_occupation(ds, run):
    add_relation(ds)
    run(ds, *QUERIES)
    assert values(ds, GND_A, SONAR.occupationLabels) == set()


def test_no_occupation_labels_without_relation(ds, run):
    add_relation(ds)
    add_occupations(ds, GND_C, ["Komponist"])
    run(ds, *QUERIES)
    assert values(ds, GND_C, SONAR.occupationLabels) == set()


# --- Repeated runs ---------------------------------------------------------


def test_second_run_keeps_one_value(ds, run):
    add_relation(ds)
    add_life_dates(ds, GND_A, ["1850-01-01"], ["1900-12-31"])
    add_occupations(ds, GND_A, ["Komponist", "Dirigent"])
    run(ds, *QUERIES)
    run(ds, *QUERIES)
    assert len(values(ds, GND_A, SONAR.lifeDates)) == 1
    assert len(values(ds, GND_A, SONAR.occupationLabels)) == 1
