PREFIXES = """
@prefix rico: <https://www.ica.org/standards/RiC/ontology#> .
@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xs:   <http://www.w3.org/2001/XMLSchema#> .
@prefix sonar: <https://data.sbb.spk-berlin.de/sonar/id/> .
@prefix gnd: <https://d-nb.info/gnd/> .
@prefix isil: <https://isil.staatsbibliothek-berlin.de/isil/> .
@prefix kpe: <https://kalliope-verbund.info/> .
@prefix iso639: <http://id.loc.gov/vocabulary/iso639-3/> .
"""


def test_correspondence_relatonships(ds, run):
    ds.parse(
        data=PREFIXES
        + """
        kpe:letter a rico:Record; 
            rico:hasAuthor gnd:A ;
            rico:hasAddressee gnd:B ;
            rico:beginningDate "1900-01-01"^^xs:date .
    """,
        format="turtle",
    )

    run(ds, "insert_correspondence.rq")

    assert ds.query("""ASK { GRAPH <https://kalliope-verbund.info/letter> {
        <https://d-nb.info/gnd/A> <info:wroteLetterTo> <https://d-nb.info/gnd/B> .
        <https://d-nb.info/gnd/B> <info:receivedLetterFrom> <https://d-nb.info/gnd/A> .
        <https://d-nb.info/gnd/B> <info:hasCorrespondent> <https://d-nb.info/gnd/A> .
        <https://d-nb.info/gnd/A> <info:hasCorrespondent> <https://d-nb.info/gnd/B> .
        <https://kalliope-verbund.info/letter> <info:referenceSource> "kalliope" .
        <https://kalliope-verbund.info/letter> <info:date> "1900-01-01"^^xsd:date .
    } }""").askAnswer


# def test_lifedates_unknown_when_no_dates(ds, run):
#     ds.parse(data=PREFIXES + """
#         <urn:l1> rico:hasAuthor gnd:A ; rico:hasAddressee gnd:B .
#         gnd:A gndo:dateOfBirth "1850"^^xsd:gYear .
#     """, format="turtle")

#     run(ds, "insert_correspondence.rq", "insert_lifeDates.rq")

#     got = {(str(s), str(o)) for s, _, o, _ in ds.quads((None, URIRef("info:lifeDates"), None, None))}
#     assert got == {("https://d-nb.info/gnd/A", "1850/unknown"),
#                    ("https://d-nb.info/gnd/B", "unknown")}
