import pytest
from rdflib import RDF, Literal, Namespace, URIRef

XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
RICO = Namespace("https://www.ica.org/standards/RiC/ontology#")
SONAR = Namespace("https://data.sbb.spk-berlin.de/sonar/id/")

GND_A = URIRef("https://d-nb.info/gnd/A")
GND_B = URIRef("https://d-nb.info/gnd/B")

LETTER = URIRef("https://kalliope-verbund.info/letter")  # Dummy-Record

# Same order as in insert_statements.sh: relations first, then dates
QUERIES = ("insert_correspondence.rq", "insert_dates_Kalliope.rq")


def add_letter(ds, author=GND_A, addressee=GND_B, date=None):
    """Letter (rico:Record) with author and addressee; None = missing. date is the raw rico:date value."""
    ds.add((LETTER, RDF.type, RICO.Record))
    if author is not None:
        ds.add((LETTER, RICO.hasAuthor, author))
    if addressee is not None:
        ds.add((LETTER, RICO.hasAddressee, addressee))
    if date is not None:
        ds.add((LETTER, RICO.date, Literal(date)))


def relations(ds):
    return set(ds.graph(LETTER).subject_objects(SONAR.hasCorrespondent))


def dates(ds):
    g = ds.graph(LETTER)

    def get(p):
        return {str(o) for o in g.objects(LETTER, p)}

    for p in (SONAR.dateYear, SONAR.dateYearBegin, SONAR.dateYearEnd):
        for o in g.objects(LETTER, p):
            assert o.datatype == XSD.gYear
    return get(SONAR.dateYear), get(SONAR.dateYearBegin), get(SONAR.dateYearEnd)


# --- Relations -------------------------------------------------------------


def test_relation_symmetric_in_reference_graph(ds, run):
    add_letter(ds)
    run(ds, *QUERIES)
    assert relations(ds) == {(GND_A, GND_B), (GND_B, GND_A)}
    g = ds.graph(LETTER)
    assert (LETTER, RDF.type, SONAR.RelationEvidence) in g
    assert (LETTER, SONAR.referenceSource, Literal("kalliope")) in g
    assert (GND_A, RDF.type, SONAR.Agent) in ds
    assert (GND_B, RDF.type, SONAR.Agent) in ds


@pytest.mark.parametrize(
    "other",
    [
        URIRef("http://viaf.org/viaf/2"),  # no GND
        Literal("https://d-nb.info/gnd/B"),  # literal instead of IRI
    ],
)
@pytest.mark.parametrize("side", ["author", "addressee"])
def test_no_relation(ds, run, side, other):
    add_letter(ds, **{side: other})
    run(ds, *QUERIES)
    assert relations(ds) == set()
    assert not any(ds.triples((LETTER, RDF.type, SONAR.RelationEvidence)))


def test_self_relation(ds, run):
    # letter from a person to themselves
    add_letter(ds, author=GND_A, addressee=GND_A)
    run(ds, *QUERIES)
    assert relations(ds) == {(GND_A, GND_A)}


@pytest.mark.parametrize("side", ["author", "addressee"])
def test_no_relation_with_one_agent(ds, run, side):
    add_letter(ds, **{side: None})
    run(ds, *QUERIES)
    assert relations(ds) == set()


# --- Dates -----------------------------------------------------------------


@pytest.mark.parametrize(
    "date, year",
    [
        ("1934-11-05", "1934"),
        ("19300809", "1930"),
        ("1934-11", "1934"),
        ("193402", "1934"),
        ("1934", "1934"),
        ("19341100", "1934"),
        ("19340000", "1934"),
        ("  1934 ", "1934"),
    ],
)
def test_single_date(ds, run, date, year):
    add_letter(ds, date=date)
    run(ds, *QUERIES)
    assert dates(ds) == ({year}, set(), set())


@pytest.mark.parametrize(
    "date, begin, end",
    [
        ("1930/1931-06", "1930", "1931"),
        ("  1930 / 1931 ", "1930", "1931"),
        ("1930-01/1930-05", "1930", "1930"),
        ("1930-05/1930-01", "1930", "1930"),  # same year: only years are compared
    ],
)
def test_range(ds, run, date, begin, end):
    add_letter(ds, date=date)
    run(ds, *QUERIES)
    assert dates(ds) == (set(), {begin}, {end})


@pytest.mark.parametrize(
    "date",
    [
        "",
        "   ",
        "0000",
        "1934-13",
        "19341132",
        "2013-5-1",
        "2013-0501",
        "193",
        "1930/",
        "1930/abc",
        "1930/1931/1932",
        "ca. 1930",
        "1931/1930",  # begin and end switched
        "19311231/1930",
    ],
)
def test_invalid_date_relation_kept(ds, run, date):
    add_letter(ds, date=date)
    run(ds, *QUERIES)
    assert dates(ds) == (set(), set(), set())
    assert relations(ds) == {(GND_A, GND_B), (GND_B, GND_A)}


def test_no_date_without_relation(ds, run):
    add_letter(ds, author=None, addressee=None, date="1934")
    run(ds, *QUERIES)
    assert not any(ds.triples((LETTER, SONAR.dateYear, None)))
