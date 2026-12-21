import unicodedata

import pytest

pytestmark = pytest.mark.integration  # marks all tests in this file, see pytest.ini

# Terms in N-Triples notation, so expected and actual values are compared as plain strings
SONAR_NS = "https://data.sbb.spk-berlin.de/sonar/id/"
GND_NS = "https://d-nb.info/gnd/"
XSD_NS = "http://www.w3.org/2001/XMLSchema#"
TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"


def sonar(local: str) -> str:
    return f"<{SONAR_NS}{local}>"


def gnd(id: str) -> str:
    return f"<{GND_NS}{id}>"


def lit(value: str) -> str:
    return f'"{value}"'


def gyear(year: str) -> str:
    return f'"{year}"^^<{XSD_NS}gYear>'


# --- Helpers ---------------------------------------------------------------


def term(b: dict) -> str:
    """One value of a SPARQL JSON result in N-Triples notation."""
    if b["type"] == "uri":
        return f"<{b['value']}>"
    # NFC: the GND writes umlauts decomposed (u + combining diaeresis), the expected values here are composed
    value = unicodedata.normalize("NFC", b["value"])
    if b.get("datatype") and b["datatype"] != f"{XSD_NS}string":  # "x" and "x"^^xsd:string are the same value
        return f'"{value}"^^<{b["datatype"]}>'
    return f'"{value}"'


def triples(rows: list[dict]) -> set:
    result = set()
    for r in rows:
        s, p, o = term(r["s"]), term(r["p"]), term(r["o"])
        if p == sonar("occupationLabels"):  # GROUP_CONCAT has no defined order: sort the labels
            o = lit("|".join(sorted(o.strip('"').split("|"))))
        result.add((s, p, o))
    return result


def graph_content(sparql, graph: str) -> set:
    return triples(sparql(f"SELECT ?s ?p ?o WHERE {{ GRAPH {graph} {{ ?s ?p ?o }} }}"))


def assert_same(actual: set, expected: set):
    missing, unexpected = sorted(expected - actual), sorted(actual - expected)
    assert not missing and not unexpected, (
        "\nmissing:\n" + "\n".join(f"  {' '.join(t)}" for t in missing)
        + "\nunexpected:\n" + "\n".join(f"  {' '.join(t)}" for t in unexpected)
    )


# --- References ------------------------------------------------------------

LETTER = "<https://kalliope-verbund.info/DE-611-HS-3696127>"
LETTER_CORPORATE_BODY = "<https://kalliope-verbund.info/DE-611-HS-3802133>"
WORK_COAUTHOR = "<https://opac.k10plus.de/PPNSET/PPN/847785823#Work>"
WORK_COEDITOR = "<https://opac.k10plus.de/PPNSET/PPN/1395013179#Work>"

SCHOENBERG, BERG = gnd("118610023"), gnd("118509322")
VOEROESMARTY, KOELCSEY = gnd("118805606"), gnd("119438399")
GEISSLER, LISZT = gnd("100483542"), gnd("118573527")
AKADEMIE_DER_KUENSTE = gnd("2015876-2") 


def test_only_expected_reference_graphs(sparql):
    rows = sparql(f"SELECT DISTINCT ?g WHERE {{ GRAPH ?g {{ ?g a {sonar('RelationEvidence')} }} }}")
    assert {term(r["g"]) for r in rows} == {LETTER, LETTER_CORPORATE_BODY, WORK_COAUTHOR, WORK_COEDITOR}


def test_letter_schoenberg_to_berg(sparql):
    # kalliope.ttl: letter from Schönberg to Berg, rico:date "19340102"
    assert_same(graph_content(sparql, LETTER), {
        (SCHOENBERG, sonar("hasCorrespondent"), BERG),
        (BERG, sonar("hasCorrespondent"), SCHOENBERG),
        (LETTER, TYPE, sonar("RelationEvidence")),
        (LETTER, sonar("referenceSource"), lit("kalliope")),
        (LETTER, sonar("dateYear"), gyear("1934")),
    })


def test_letter_schoenberg_to_corporate_body(sparql):
    # kalliope.ttl: letter from Schönberg to the Akademie der Künste (GND corporate body), rico:date "1933-03-20"
    assert_same(graph_content(sparql, LETTER_CORPORATE_BODY), {
        (SCHOENBERG, sonar("hasCorrespondent"), AKADEMIE_DER_KUENSTE),
        (AKADEMIE_DER_KUENSTE, sonar("hasCorrespondent"), SCHOENBERG),
        (LETTER_CORPORATE_BODY, TYPE, sonar("RelationEvidence")),
        (LETTER_CORPORATE_BODY, sonar("referenceSource"), lit("kalliope")),
        (LETTER_CORPORATE_BODY, sonar("dateYear"), gyear("1933")),
    })


def test_work_co_authors(sparql):
    # k10plus.ttl: two authors (aut); the composers (cmp) and the dedicatee (dte) are no relations.
    # Publication with bf:date "1878" and bflc:simpleDate "[ca. 1878]"
    assert_same(graph_content(sparql, WORK_COAUTHOR), {
        (VOEROESMARTY, sonar("hasCoAuthor"), KOELCSEY),
        (KOELCSEY, sonar("hasCoAuthor"), VOEROESMARTY),
        (WORK_COAUTHOR, TYPE, sonar("RelationEvidence")),
        (WORK_COAUTHOR, sonar("referenceSource"), lit("k10plus")),
        (WORK_COAUTHOR, sonar("dateYear"), gyear("1878")),
        (WORK_COAUTHOR, sonar("simpleDate"), lit("[ca. 1878]")),
    })


def test_work_co_editors(sparql):
    # k10plus.ttl: two editors (edt); the single author (aut) has no co-author.
    # Publication with bf:date "1869" and bflc:simpleDate "[1869]"
    assert_same(graph_content(sparql, WORK_COEDITOR), {
        (GEISSLER, sonar("hasCoEditor"), LISZT),
        (LISZT, sonar("hasCoEditor"), GEISSLER),
        (WORK_COEDITOR, TYPE, sonar("RelationEvidence")),
        (WORK_COEDITOR, sonar("referenceSource"), lit("k10plus")),
        (WORK_COEDITOR, sonar("dateYear"), gyear("1869")),
        (WORK_COEDITOR, sonar("simpleDate"), lit("[1869]")),
    })


# --- Agent data ------------------------------------------------------------


def test_agent_data(sparql):
    # gnd-person.ttl / gnd-koerperschaft.ttl / gnd-sachbegriff.ttl; only agents with a relation, occupation labels sorted.
    # None: no triple expected
    rows = sparql(f"""
        SELECT ?s ?p ?o WHERE {{
            {{ ?s a {sonar('Agent')} . BIND({TYPE} AS ?p) BIND({sonar('Agent')} AS ?o) }}
            UNION
            {{ VALUES ?p {{ {sonar('lifeDates')} {sonar('occupationLabels')} }} ?s ?p ?o }}
        }}
    """)
    expected = {
        SCHOENBERG: ("1874-09-13/1951-07-14", "Dirigent|Komponist|Künstler|Maler|Musiklehrer"),
        BERG: ("1885-02-09/1935-12-24", "Komponist"),
        VOEROESMARTY: ("1800-12-01/1855-11-19", "Abgeordneter|Linguist|Redakteur|Schriftsteller|Übersetzer"),
        KOELCSEY: ("1790-08-08/1838-08-24", "Abgeordneter|Notar|Schriftsteller"),
        GEISSLER: ("1802-04-28/1868-08-23", "Herausgeber|Kantor|Komponist|Organist"),
        LISZT: ("1811-10-22/1886-07-31", "Dirigent|Komponist|Musiker|Pianist"),
        # corporate body: gndo:dateOfEstablishment taken over unchanged, no occupations in the GND
        AKADEMIE_DER_KUENSTE: ("01.10.1993/unknown", None),
    }
    assert_same(triples(rows), {
        triple
        for agent, (life_dates, occupations) in expected.items()
        for triple in (
            (agent, TYPE, sonar("Agent")),
            (agent, sonar("lifeDates"), lit(life_dates)) if life_dates else None,
            (agent, sonar("occupationLabels"), lit(occupations)) if occupations else None,
        )
        if triple
    })
