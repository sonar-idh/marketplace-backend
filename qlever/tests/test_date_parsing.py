import pytest
from rdflib import Literal, Namespace, URIRef

XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
RICO = Namespace("https://www.ica.org/standards/RiC/ontology#")
SONAR = Namespace("https://data.sbb.spk-berlin.de/sonar/id/")

REC = URIRef("https://kalliope-verbund.info/letter") # Dummy-Record


def years(ds):
    def get(p):
        return {str(o) for o in ds.objects(REC, p)}

    for p in (SONAR.dateYear, SONAR.dateYearBegin, SONAR.dateYearEnd):
        for o in ds.objects(REC, p):
            assert o.datatype == XSD.gYear
    return get(SONAR.dateYear), get(SONAR.dateYearBegin), get(SONAR.dateYearEnd)


@pytest.mark.parametrize(
    "normal, year",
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
def test_single_date(ds, run, normal, year):
    ds.add((REC, RICO.date, Literal(normal)))
    run(ds, "insert_dates.rq")
    assert years(ds) == ({year}, set(), set())


@pytest.mark.parametrize(
    "normal, begin, end",
    [
        ("1930/1931-06", "1930", "1931"),
        ("19311231/1930", "1930", "1931"),  # begin and end switched
        ("  1930 / 1931 ", "1930", "1931"),
        ("1930-01/1930-05", "1930", "1930"),  
    ],
)
def test_range(ds, run, normal, begin, end):
    ds.add((REC, RICO.date, Literal(normal)))
    run(ds, "insert_dates.rq")
    assert years(ds) == (set(), {begin}, {end})


@pytest.mark.parametrize(
    "normal",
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
    ],
)
def test_invalid(ds, run, normal):
    ds.add((REC, RICO.date, Literal(normal)))
    run(ds, "insert_dates.rq")
    assert years(ds) == (set(), set(), set())
