# Overview: EAD → RiC-O transformation

`ead2rico_main.xsl` transforms archival finding aids in **EAD 2002** format (as exported by Kalliope) into **Records in Contexts – Ontology (RiC-O) 1.1** and writes them as **Turtle (RDF)**.

- **Input:** an EAD document with `<archdesc>` (fonds) and arbitrarily nested `<c>` elements (archival descriptions).
- **Output:** Turtle serialization containing one `rico:Record` per letter (`<c>` with `genreform = 'Brief'`).
- **XSLT processor:** Saxon-HE or SaxonC-HE (XSLT 3.0). Saxon-B (`saxonb-xslt`) does not support XSLT 3.0 / XPath 3.1.

The transformation consists of two stylesheets: `ead2rico_main.xsl` is the entry point and contains the mapping rules; `ead2rico_helpers.xsl` provides helper functions for writing Turtle literals and validating GND numbers.

# Usage

```bash
java -cp /usr/share/java/Saxon-HE.jar net.sf.saxon.Transform \
      -s:ead_DE-1_5364_test.xml -xsl:ead2rico_main.xsl -o:out.ttl
```

Or via the SaxonC-HE Python binding:

```python
from saxonche import PySaxonProcessor

with PySaxonProcessor(license=False) as proc:
    exe = proc.new_xslt30_processor().compile_stylesheet(
        stylesheet_file="ead2rico_main.xsl"
    )
    exe.transform_to_file(source_file="ead_DE-1_5364_test.xml", output_file="out.ttl")
```

`ead2rico_helpers.xsl` must be in the same directory as `ead2rico_main.xsl` (relative `xsl:include href="..."`).

# Prefixes

The `@prefix` declarations are hard-coded in the stylesheet (`match="/"`):

| Prefix          | IRI                                            | Usage                                                     |
| --------------- | ---------------------------------------------- | --------------------------------------------------------- |
| `rico`          | `https://www.ica.org/standards/RiC/ontology#`  | RiC-O classes and properties                              |
| `gnd`           | `https://d-nb.info/gnd/`                       | GND authority data (persons, corporate bodies)            |
| `kpe`           | `https://kalliope-verbund.info/`               | Kalliope resources (archival descriptions)                |


# Processing flow

1. **`match="/"`** — writes the `@prefix` declarations and applies templates to `//*:archdesc`.
2. **`match="*:archdesc"`** — applies templates to all `.//*:c` in the document (not only direct `dsc/c` children). No triples are written for the fonds itself.
3. **`match="*:c"`** — creates a `rico:Record` **only** if `controlaccess/genreform` has the value `Brief`; all other `<c>` elements are ignored.

# Mapping EAD → RiC-O

## Archival descriptions: `c` → `rico:Record`

Created only if `controlaccess/genreform = 'Brief'`.

| EAD source                                                                                 | RiC-O                 | Note                                                                 |
| ------------------------------------------------------------------------------------------ | --------------------- | -------------------------------------------------------------------- |
| `@id`                                                                                      | (subject IRI)         | `kpe:` + `@id`                                                       |
| `(did/unitdate[@label='Entstehungsdatum' and @normal])[1]/@normal`                         | `rico:date`           | untyped literal with the raw `@normal` value (e.g. `"19300809"`, `"1930/1932"`); only the first creation date is used |
| `(did/unitdate[@label='Entstehungsdatum'])[1]`                                             | `rico:expressedDate`  | literal with the free-text date (e.g. `"09.08.1930"`); only the first creation date is used |
| `controlaccess/(persname\|corpname)[@role='Verfasser' and @source='GND']/@authfilenumber`  | `rico:hasAuthor`      | as `gnd:<number>`, validated via `f:gnd-ids`          |
| `controlaccess/(persname\|corpname)[@role='Adressat' and @source='GND']/@authfilenumber`   | `rico:hasAddressee`   | as `gnd:<number>`, validated via `f:gnd-ids`         |

`rico:date` is deliberately left as a raw string. Converting it into typed year values is done downstream via SPARQL, not in the XSLT.

# Helper functions (`ead2rico_helpers.xsl`)

| Function          | Purpose                                                                                       |
| ----------------- | --------------------------------------------------------------------------------------------- |
| `f:lit($t)`       | Builds a Turtle string literal (`normalize-space` + escaping via `f:esc`)                     |
| `f:esc($t)`       | Escapes backslashes, quotes, newlines, carriage returns and tabs for Turtle                   |
| `f:gnd-ids($t)`   | Extracts valid GND numbers from a value (see the [Wikidata regex](https://www.wikidata.org/wiki/Property:P227)). Splits on any character outside `[0-9X-]`, so values like `(DE-588)4021477-1` or `https://d-nb.info/gnd/118610023` are repaired; invalid values yield no triple |

# IRI strategy

No local agent entities are created. Resource IRIs are built directly from the source data:

- **Own resources** (archival descriptions): `kpe:` + `@id`.
- **GND-referenced entities** (persons, corporate bodies): `gnd:` + GND number, only if `@source='GND'` and `@authfilenumber` contains a valid GND number. The output only references the GND IRI; no `rico:Person`/`rico:CorporateBody` triples are produced.
- Anything without a valid GND reference (e.g. "Unbekannt", plain KPE entries) is simply omitted.

# Tests

`tests/test_ead_xslt.py` (pytest) runs `ead2rico_main.xsl` as a Saxon-HE subprocess on two source files and checks the Turtle output with `rdflib`. The path to the Saxon jar can be set via the environment variable `SAXON_HE_JAR` (default: `/usr/share/java/Saxon-HE.jar`).

| Fixture             | Source file                  | Purpose                                                                     |
| ------------------- | ---------------------------- | --------------------------------------------------------------------------- |
| `graph`             | `ead_DE-1_5364_test.xml`     | real Kalliope excerpt; checks the mapping against actual data               |
| `transform_snippet` | `tests/ead_test_snippet.xml` | minimal hand-written EAD document for edge cases not present in the excerpt |

**Covered cases:**

- **Turtle validity**: output is parseable, non-empty Turtle
- **Records**: number of `rico:Record` matches the number of letter `<c>` elements (39), `rico:hasAuthor`/`rico:hasAddressee`, addressee without GND reference (e.g. "Unbekannt") is **not** captured, corporate body as addressee
- **Dates**: `rico:date` (normalized value) and `rico:expressedDate` (free text); only the first of several creation dates is extracted
- **Filter logic**: a `<c>` without `genreform='Brief'` produces no `rico:Record`
- **GND validation**: malformed `@authfilenumber` values (`(DE-588)…`, full d-nb URL) are reduced to the plain GND number

# Example output (excerpt)

```turtle
@prefix rico: <https://www.ica.org/standards/RiC/ontology#> .
@prefix gnd: <https://d-nb.info/gnd/> .
@prefix kpe: <https://kalliope-verbund.info/> .

# ===== Records =====

kpe:DE-611-HS-3695945 a rico:Record ;
    rico:date "19300809" ;
    rico:expressedDate "09.08.1930" ;
    rico:hasAuthor gnd:118610023 ;
    rico:hasAddressee gnd:118509322 .
```

# Known limitations and open items

- **Only `<c>` elements with `genreform = 'Brief'` become `rico:Record`.** Other description levels are ignored.
- **No fonds (`rico:RecordSet`) and no hierarchy in the output.** The current mapping produces neither the fonds nor relations between records and the fonds (e.g. `rico:isOrWasIncludedIn`); the `<c>` nesting is not reproduced.
- **Only a small set of properties is mapped.** Title, identifier/shelfmark, language, place, subject, documentary form type and holder are currently not transformed.
- **No agent entities.** Persons and corporate bodies are only referenced as GND IRIs; agents without a valid GND number do not appear in the output.
- **Only the first creation date** is used if a `<c>` has several `unitdate[@label='Entstehungsdatum']`.
