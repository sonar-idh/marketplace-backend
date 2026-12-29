import pytest
from rdflib import RDF, Literal, Namespace, URIRef

XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
BF = Namespace("http://id.loc.gov/ontologies/bibframe/")
BFLC = Namespace("http://id.loc.gov/ontologies/bflc/")
REL = Namespace("http://id.loc.gov/vocabulary/relators/")
SONAR = Namespace("https://data.sbb.spk-berlin.de/sonar/id/")
EX = Namespace("http://example.org/")

GND_A = URIRef("https://d-nb.info/gnd/1")
GND_B = URIRef("https://d-nb.info/gnd/2")
GND_C = URIRef("https://d-nb.info/gnd/3")

WORK = EX.work  # Dummy-Record

# Same order as in insert_statements.sh: relations first, then dates
QUERIES = ("insert_coeditors.rq", "insert_coauthors.rq", "insert_dates_K10plus.rq")

RELATIONS = [
    pytest.param(REL.aut, SONAR.hasCoAuthor, id="coauthors"),
    pytest.param(REL.edt, SONAR.hasCoEditor, id="coeditors"),
]


def add_work(ds, agents=((GND_A, REL.aut), (GND_B, REL.aut)), activities=()):
    """Work with contributions (agent, role) and one instance with a Publication activity (bf:date, bflc:simpleDate) per entry; None = missing."""
    ds.add((WORK, RDF.type, BF.Work))
    for i, (agent, role) in enumerate(agents):
        c = EX[f"contribution{i}"]
        ds.add((WORK, BF.contribution, c))
        ds.add((c, BF.agent, agent))
        ds.add((c, BF.role, role))
    for i, (date, simple) in enumerate(activities):
        inst, act = EX[f"instance{i}"], EX[f"activity{i}"]
        ds.add((inst, RDF.type, BF.Instance))
        ds.add((inst, BF.instanceOf, WORK))
        ds.add((inst, BF.provisionActivity, act))
        ds.add((act, RDF.type, BF.Publication))
        if date is not None:
            ds.add((act, BF.date, Literal(date)))
        if simple is not None:
            ds.add((act, BFLC.simpleDate, Literal(simple)))


def relations(ds, predicate):
    return set(ds.graph(WORK).subject_objects(predicate))


def dates(ds):
    g = ds.graph(WORK)

    def get(p):
        return {str(o) for o in g.objects(WORK, p)}

    for p in (SONAR.dateYear, SONAR.dateYearBegin, SONAR.dateYearEnd):
        for o in g.objects(WORK, p):
            assert o.datatype == XSD.gYear
    return (
        get(SONAR.dateYear),
        get(SONAR.dateYearBegin),
        get(SONAR.dateYearEnd),
        get(SONAR.simpleDate),
    )


# --- Relations -------------------------------------------------------------


@pytest.mark.parametrize("role, predicate", RELATIONS)
def test_relation_symmetric_in_reference_graph(ds, run, role, predicate):
    add_work(ds, agents=((GND_A, role), (GND_B, role)))
    run(ds, *QUERIES)
    assert relations(ds, predicate) == {(GND_A, GND_B), (GND_B, GND_A)}
    g = ds.graph(WORK)
    assert (WORK, RDF.type, SONAR.RelationEvidence) in g
    assert (WORK, SONAR.referenceSource, Literal("k10plus")) in g
    assert (GND_A, RDF.type, SONAR.Agent) in ds
    assert (GND_B, RDF.type, SONAR.Agent) in ds


@pytest.mark.parametrize("role, predicate", RELATIONS)
def test_three_agents_all_pairs(ds, run, role, predicate):
    add_work(ds, agents=((GND_A, role), (GND_B, role), (GND_C, role)))
    run(ds, *QUERIES)
    pairs = {(GND_A, GND_B), (GND_A, GND_C), (GND_B, GND_C)}
    assert relations(ds, predicate) == pairs | {(b, a) for a, b in pairs}


@pytest.mark.parametrize("role, predicate", RELATIONS)
@pytest.mark.parametrize(
    "other",
    [
        URIRef("http://viaf.org/viaf/2"),  # no GND
        Literal("https://d-nb.info/gnd/2"),  # literal instead of IRI
    ],
)
def test_no_relation(ds, run, role, predicate, other):
    add_work(ds, agents=((GND_A, role), (other, role)))
    run(ds, *QUERIES)
    assert relations(ds, predicate) == set()


@pytest.mark.parametrize("role, predicate", RELATIONS)
def test_no_self_relation(ds, run, role, predicate):
    # same person in two different contributions with the same role does not create self relation
    add_work(ds, agents=((GND_A, role), (GND_A, role)))
    run(ds, *QUERIES)
    assert relations(ds, predicate) != {(GND_A, GND_A)}


@pytest.mark.parametrize("role, predicate", RELATIONS)
def test_single_agent_no_self_relation(ds, run, role, predicate):
    # one contribution is never paired with itself
    add_work(ds, agents=((GND_A, role),))
    run(ds, *QUERIES)
    assert relations(ds, predicate) == set()


def test_roles_are_not_mixed(ds, run):
    add_work(ds, agents=((GND_A, REL.aut), (GND_B, REL.edt)))
    run(ds, *QUERIES)
    assert relations(ds, SONAR.hasCoAuthor) == set()
    assert relations(ds, SONAR.hasCoEditor) == set()


# --- Dates -----------------------------------------------------------------


@pytest.mark.parametrize(
    "activities, expected",
    [
        # Singular year with simpleDate of the same activity
        ([("1983", "[1983]")], ({"1983"}, set(), set(), {"[1983]"})),
        # Ranges
        ([("1885/1898", None)], (set(), {"1885"}, {"1898"}, set())),
        ([("1870/9999", None)], (set(), {"1870"}, set(), set())),  # 9999 = open end
        ([("1885/..", None)], (set(), {"1885"}, set(), set())),
        ([("18XX/XXXX", "18XX-")], (set(), {"1800"}, set(), {"18XX-"})),
        # Earliest date wins; simpleDate of another activity is not taken
        ([("1983", "[1983]"), ("1870/9999", None)], (set(), {"1870"}, set(), set())),
        # Equal year: candidate with simpleDate wins
        ([("1885", None), ("1885", "1885")], ({"1885"}, set(), set(), {"1885"})),
        # Only simpleDate
        ([(None, "o.J.")], (set(), set(), set(), {"o.J."})),
        # Invalid range: only simpleDate remains
        ([("1898/1885", "1898-1885")], (set(), set(), set(), {"1898-1885"})),
        # Several activities with only simpleDate: exactly one (alphabetically smallest)
        (
            [(None, "o.J."), (None, "ca. 1980"), (None, "1983")],
            (set(), set(), set(), {"1983"}),
        ),
        # simpleDate is never normalized
        ([(None, "1983")], (set(), set(), set(), {"1983"})),
    ],
)
def test_dates(ds, run, activities, expected):
    add_work(ds, activities=activities)
    run(ds, *QUERIES)
    assert dates(ds) == expected


@pytest.mark.parametrize(
    "activities",
    [
        [],  # no instance
        [(None, None)],  # Publication without date
        [("1898/1885", None)],  # invalid range without simpleDate
        [("ca. 1930", None)],  # no EDTF
        [("1983-05", None)],  # unsupported format
        [(None, "   ")],  # empty simpleDate
    ],
)
def test_no_date_relation_kept(ds, run, activities):
    add_work(ds, activities=activities)
    run(ds, *QUERIES)
    assert dates(ds) == (set(), set(), set(), set())
    assert relations(ds, SONAR.hasCoAuthor) == {(GND_A, GND_B), (GND_B, GND_A)}


def test_one_date_for_coauthors_and_coeditors(ds, run):
    add_work(
        ds,
        agents=((GND_A, REL.aut), (GND_B, REL.aut), (GND_A, REL.edt), (GND_C, REL.edt)),
        activities=[("1983", "[1983]")],
    )
    run(ds, *QUERIES)
    assert dates(ds) == ({"1983"}, set(), set(), {"[1983]"})


def test_no_date_without_relation(ds, run):
    add_work(ds, agents=((GND_A, REL.aut),), activities=[("1983", "[1983]")])
    run(ds, *QUERIES)
    assert not any(ds.triples((WORK, SONAR.dateYear, None)))
    assert not any(ds.triples((WORK, SONAR.simpleDate, None)))
