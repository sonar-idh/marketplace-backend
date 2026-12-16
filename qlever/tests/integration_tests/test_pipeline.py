import pytest

pytestmark = pytest.mark.integration  # marks all tests in this file, see pytest.ini

PREFIXES = """
PREFIX sonar: <https://data.sbb.spk-berlin.de/sonar/id/>
PREFIX gnd: <https://d-nb.info/gnd/>
PREFIX kpe: <https://kalliope-verbund.info/>
"""

SCHOENBERG = "https://d-nb.info/gnd/118610023"
BERG = "https://d-nb.info/gnd/118509322"
LETTER = "https://kalliope-verbund.info/DE-611-HS-3696127"


def test_correspondence_both_directions(sparql):
    # kalliope.ttl: letter from Schönberg (author) to Berg (addressee).
    # After the full pipeline, the relation has to be in the full index in both directions, inside the named graph of the letter.
    rows = sparql(PREFIXES + """
        SELECT ?g ?source ?target WHERE {
          GRAPH ?g { ?source sonar:hasCorrespondent ?target }
        }
    """)

    found = {(r["g"]["value"], r["source"]["value"], r["target"]["value"]) for r in rows}

    assert found == {
        (LETTER, SCHOENBERG, BERG),
        (LETTER, BERG, SCHOENBERG),
    }
