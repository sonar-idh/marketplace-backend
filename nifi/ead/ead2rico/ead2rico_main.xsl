<?xml version="1.0" encoding="UTF-8"?>
<!--
  ead2rico_main.xsl  —  EAD (Kalliope/EAD 2002) -> RiC-O 1.1 (Turtle)
  XSLT 3.0 (Saxon-HE / SaxonC-HE). saxonb-xslt (Saxon-B) does NOT support XSLT-3.0/XPath-3.1.

  Usage:
    java -cp /usr/share/java/Saxon-HE.jar net.sf.saxon.Transform \
      -s:ead_DE-1_5364_test.xml -xsl:ead2rico_main.xsl -o:out.ttl
-->
<xsl:stylesheet version="3.0"
  xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
  xmlns:xs="http://www.w3.org/2001/XMLSchema"
  xmlns:f="urn:local:funcs"
  exclude-result-prefixes="xs f">

  <xsl:output method="text" encoding="UTF-8" />
  <xsl:strip-space elements="*" />

  <!-- ============ Integrate functions from helpers sytlesheet ============ -->
  <xsl:include
    href="ead2rico_helpers.xsl" />

  <!-- ============ Prefixes ============ -->
  <xsl:template
    match="/">
    <xsl:text>@prefix rico: &lt;https://www.ica.org/standards/RiC/ontology#&gt; .&#10;</xsl:text>
    <xsl:text>@prefix gnd: &lt;https://d-nb.info/gnd/&gt; .&#10;</xsl:text>
    <xsl:text>@prefix kpe: &lt;https://kalliope-verbund.info/&gt; .&#10;</xsl:text>

    <xsl:apply-templates
      select="//*:archdesc" />

  </xsl:template>

  <!-- ============ Records (Verzeichnungseinheiten) ============ -->

  <xsl:template
    match="*:archdesc">
    <xsl:text>&#10;# ===== Records =====&#10;&#10;</xsl:text>
    <xsl:apply-templates
      select=".//*:c" />
  </xsl:template>

  <xsl:template match="*:c">
    <xsl:if
      test="*:controlaccess/*:genreform = 'Brief'">
      <xsl:variable name="iri" select="string(@id)" />

      <!-- Create instance of rico:Record for each record -->
      <xsl:value-of
        select="'kpe:' || $iri || ' a rico:Record'" />

      <!-- Normalized creation date is captured as rico:date. Only the first given creation date is
      extracted if multiple options are provided. -->
      <xsl:for-each
        select="*:did/*:unitdate[@label='Entstehungsdatum' and @normal][1]">
        <xsl:value-of
          select="' ;&#10;    rico:date ' || f:lit(string(@normal))" />
      </xsl:for-each>

      <!-- Free text creation date is captured as rico:expressedDate. Only the first given creation
      date is extracted if multiple options are provided.  -->
      <xsl:for-each
        select="*:did/*:unitdate[@label='Entstehungsdatum'][1]">
        <xsl:value-of
          select="' ;&#10;    rico:expressedDate ' || f:lit(.)" />
      </xsl:for-each>

      <!-- Verfasser -> rico:hasAuthor (persname and corpname) -->
      <xsl:for-each
        select="distinct-values(*:controlaccess/(*:persname|*:corpname)[@role='Verfasser' and @source='GND']/@authfilenumber ! f:gnd-ids(.)[1])">
        <xsl:value-of
          select="' ;&#10;    rico:hasAuthor gnd:' || ." />
      </xsl:for-each>

      <!-- Adressat -> rico:hasAddressee (persname and corpname) -->
      <xsl:for-each
        select="distinct-values(*:controlaccess/(*:persname|*:corpname)[@role='Adressat' and @source='GND']/@authfilenumber ! f:gnd-ids(.)[1])">
        <xsl:value-of select="' ;&#10;    rico:hasAddressee gnd:' || ." />
      </xsl:for-each>
      <xsl:text> .&#10;&#10;</xsl:text>
    </xsl:if>

  </xsl:template>
</xsl:stylesheet>