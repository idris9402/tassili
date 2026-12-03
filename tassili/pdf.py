"""Render a human-readable invoice PDF and turn it into a Factur-X PDF
(PDF/A-3 with the CII XML embedded as ``factur-x.xml``).
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pikepdf
from pikepdf import Array, Dictionary, Name

from .cii import to_cii
from .model import Invoice

FONT_DIR = Path(__file__).parent / "fonts"
FACTURX_FILENAME = "factur-x.xml"
FACTURX_NS = "urn:factur-x:pdfa:CrossIndustryDocument:invoice:1p0#"


# ---------------------------------------------------------------------------
# 1. Visual PDF (reportlab, embedded TrueType fonts as PDF/A requires)
# ---------------------------------------------------------------------------
def _amount(value: Decimal, currency: str) -> str:
    s = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{s} {currency}"


def render_pdf(inv: Invoice) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    pdfmetrics.registerFont(TTFont("Tassili", str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("Tassili-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
    from functools import partial

    from reportlab.pdfgen.canvas import Canvas

    # PDF/A forbids non-embedded fonts: stop reportlab from referencing Helvetica.
    canvasmaker = partial(Canvas, initialFontName="Tassili")

    base = ParagraphStyle("base", fontName="Tassili", fontSize=9, leading=12)
    bold = ParagraphStyle("bold", parent=base, fontName="Tassili-Bold")
    title = ParagraphStyle("title", parent=bold, fontSize=18, leading=22)

    def party_block(label: str, p) -> list:
        rows = [f"<b>{label}</b>", p.name]
        if p.address:
            rows.append(p.address)
        rows.append(" ".join(x for x in (p.postcode, p.city) if x) + f" ({p.country})")
        legal = p.legal_identifier
        if legal:
            rows.append(f"SIREN : {legal[0]}" if legal[1] == "0002" else
                        f"ID{' (' + legal[1] + ')' if legal[1] else ''} : {legal[0]}")
        if p.vat_id:
            rows.append(f"TVA : {p.vat_id}")
        return [Paragraph(r, base if i else bold) for i, r in enumerate(rows)]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Facture {inv.number}", author=inv.seller.name, subject="Factur-X invoice", creator="Tassili",
    )
    kind = "AVOIR" if inv.type_code == "381" else "FACTURE"
    story = [
        Paragraph(f"{kind} N° {inv.number}", title),
        Paragraph(f"Date : {inv.issue_date:%d/%m/%Y}"
                  + (f" — Échéance : {inv.due_date:%d/%m/%Y}" if inv.due_date else ""), base),
        Spacer(1, 8 * mm),
    ]
    parties = Table([[party_block("Vendeur", inv.seller), party_block("Client", inv.buyer)]], colWidths=[87 * mm, 87 * mm])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [parties, Spacer(1, 8 * mm)]

    cur = inv.currency
    data = [["Désignation", "Qté", "PU HT", "TVA", "Total HT"]]
    for line in inv.lines:
        data.append([Paragraph(line.description, base), f"{line.quantity.normalize():f}",
                     _amount(line.unit_price, cur), f"{line.vat_rate.normalize():f} %", _amount(line.net, cur)])
    t = Table(data, colWidths=[78 * mm, 16 * mm, 28 * mm, 18 * mm, 34 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Tassili", 9),
        ("FONT", (0, 0), (-1, 0), "Tassili-Bold", 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#cccccc")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story += [t, Spacer(1, 6 * mm)]

    totals = [["Total HT", _amount(inv.total_net, cur)]]
    for (cat, rate), g in sorted(inv.vat_breakdown().items(), key=lambda kv: (kv[0][0], kv[0][1])):
        label = f"TVA {rate.normalize():f} %" if cat in ("S", "Z") else f"TVA ({cat})"
        totals.append([label, _amount(g["tax"], cur)])
    totals.append(["Total TTC", _amount(inv.total_gross, cur)])
    tt = Table(totals, colWidths=[40 * mm, 40 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Tassili", 9),
        ("FONT", (0, -1), (-1, -1), "Tassili-Bold", 10),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.black),
    ]))
    story += [tt, Spacer(1, 8 * mm)]

    if inv.order_reference:
        story.append(Paragraph(f"Réf. commande : {inv.order_reference}", base))
    if inv.buyer_reference:
        story.append(Paragraph(f"Réf. acheteur : {inv.buyer_reference}", base))
    if inv.preceding_invoice:
        story.append(Paragraph(f"Avoir relatif à la facture : {inv.preceding_invoice}", base))
    if inv.exemption_reason:
        story.append(Paragraph(f"Motif d'exonération de TVA : {inv.exemption_reason}", base))
    if inv.payment_terms:
        story.append(Paragraph(f"Conditions de paiement : {inv.payment_terms}", base))
    if inv.payment_iban:
        story.append(Paragraph(f"IBAN : {inv.payment_iban}", base))
    if inv.note:
        story.append(Paragraph(inv.note, base))

    doc.build(story, canvasmaker=canvasmaker)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 2. Factur-X: attach XML, PDF/A-3 metadata, output intent
# ---------------------------------------------------------------------------
def _xmp(title: str, author: str, conformance: str = "EN 16931") -> bytes:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    return f"""<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">
   <pdfaid:part>3</pdfaid:part>
   <pdfaid:conformance>B</pdfaid:conformance>
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">
   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">{esc(title)}</rdf:li></rdf:Alt></dc:title>
   <dc:creator><rdf:Seq><rdf:li>{esc(author)}</rdf:li></rdf:Seq></dc:creator>
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:pdf="http://ns.adobe.com/pdf/1.3/">
   <pdf:Producer>Tassili</pdf:Producer>
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/">
   <xmp:CreatorTool>Tassili</xmp:CreatorTool>
   <xmp:CreateDate>{now}</xmp:CreateDate>
   <xmp:ModifyDate>{now}</xmp:ModifyDate>
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:fx="{FACTURX_NS}">
   <fx:DocumentType>INVOICE</fx:DocumentType>
   <fx:DocumentFileName>{FACTURX_FILENAME}</fx:DocumentFileName>
   <fx:Version>1.0</fx:Version>
   <fx:ConformanceLevel>{conformance}</fx:ConformanceLevel>
  </rdf:Description>
  <rdf:Description rdf:about=""
    xmlns:pdfaExtension="http://www.aiim.org/pdfa/ns/extension/"
    xmlns:pdfaSchema="http://www.aiim.org/pdfa/ns/schema#"
    xmlns:pdfaProperty="http://www.aiim.org/pdfa/ns/property#">
   <pdfaExtension:schemas>
    <rdf:Bag>
     <rdf:li rdf:parseType="Resource">
      <pdfaSchema:schema>Factur-X PDFA Extension Schema</pdfaSchema:schema>
      <pdfaSchema:namespaceURI>{FACTURX_NS}</pdfaSchema:namespaceURI>
      <pdfaSchema:prefix>fx</pdfaSchema:prefix>
      <pdfaSchema:property>
       <rdf:Seq>
        <rdf:li rdf:parseType="Resource"><pdfaProperty:name>DocumentFileName</pdfaProperty:name><pdfaProperty:valueType>Text</pdfaProperty:valueType><pdfaProperty:category>external</pdfaProperty:category><pdfaProperty:description>name of the embedded XML invoice file</pdfaProperty:description></rdf:li>
        <rdf:li rdf:parseType="Resource"><pdfaProperty:name>DocumentType</pdfaProperty:name><pdfaProperty:valueType>Text</pdfaProperty:valueType><pdfaProperty:category>external</pdfaProperty:category><pdfaProperty:description>INVOICE</pdfaProperty:description></rdf:li>
        <rdf:li rdf:parseType="Resource"><pdfaProperty:name>Version</pdfaProperty:name><pdfaProperty:valueType>Text</pdfaProperty:valueType><pdfaProperty:category>external</pdfaProperty:category><pdfaProperty:description>The actual version of the Factur-X XML schema</pdfaProperty:description></rdf:li>
        <rdf:li rdf:parseType="Resource"><pdfaProperty:name>ConformanceLevel</pdfaProperty:name><pdfaProperty:valueType>Text</pdfaProperty:valueType><pdfaProperty:category>external</pdfaProperty:category><pdfaProperty:description>The conformance level of the embedded Factur-X data</pdfaProperty:description></rdf:li>
       </rdf:Seq>
      </pdfaSchema:property>
     </rdf:li>
    </rdf:Bag>
   </pdfaExtension:schemas>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>""".encode("utf-8")


def _is_embedded(font) -> bool:
    desc = font.get("/DescendantFonts")
    if desc is not None:
        font = desc[0]
    fd = font.get("/FontDescriptor")
    return fd is not None and any(k in fd for k in ("/FontFile", "/FontFile2", "/FontFile3"))


def _replace_unembedded_fonts(pdf: pikepdf.Pdf) -> None:
    """reportlab always declares a Helvetica /F1 resource (only used for the
    initial, text-less font selection). PDF/A requires every font to be
    embedded, so point such entries at an embedded font instead."""
    for page in pdf.pages:
        fonts = page.Resources.get("/Font")
        if fonts is None:
            continue
        embedded = None
        for f in fonts.values():
            if _is_embedded(f):
                embedded = f
                break
        if embedded is None:
            continue
        for name, f in list(fonts.items()):
            if not _is_embedded(f):
                fonts[name] = embedded


def embed_facturx(pdf_bytes: bytes, xml: bytes, title: str = "Invoice", author: str = "") -> bytes:
    """Return a Factur-X PDF: *pdf_bytes* with *xml* attached as factur-x.xml."""
    pdf = pikepdf.open(io.BytesIO(pdf_bytes))

    _replace_unembedded_fonts(pdf)

    spec = pikepdf.AttachedFileSpec(pdf, xml, mime_type="text/xml", description="Factur-X invoice")
    pdf.attachments[FACTURX_FILENAME] = spec
    fs_obj = pdf.Root.Names.EmbeddedFiles.Names[1]
    fs_obj.AFRelationship = Name.Data
    pdf.Root.AF = Array([fs_obj])

    icc_path = Path(pikepdf.__file__).parent / "pdfa" / "data" / "sRGB.icc"
    icc = pdf.make_stream(icc_path.read_bytes())
    icc.N = 3
    pdf.Root.OutputIntents = Array([Dictionary(
        Type=Name.OutputIntent, S=Name.GTS_PDFA1,
        OutputConditionIdentifier=pikepdf.String("sRGB IEC61966-2.1"),
        DestOutputProfile=icc,
    )])

    meta = pdf.make_stream(_xmp(title, author))
    meta.Type = Name.Metadata
    meta.Subtype = Name.XML
    pdf.Root.Metadata = meta
    pdf.Root.MarkInfo = Dictionary(Marked=True)

    out = io.BytesIO()
    pdf.save(out, fix_metadata_version=False)
    return out.getvalue()


def extract_xml(pdf_bytes: bytes) -> bytes | None:
    """Return the embedded Factur-X / ZUGFeRD XML, or None."""
    pdf = pikepdf.open(io.BytesIO(pdf_bytes))
    for name in (FACTURX_FILENAME, "zugferd-invoice.xml", "xrechnung.xml"):
        if name in pdf.attachments:
            return pdf.attachments[name].get_file().read_bytes()
    return None


def make_facturx(inv: Invoice, xml: bytes | None = None) -> bytes:
    """Factur-X PDF for *inv* (XML generated with :func:`tassili.to_cii` if omitted)."""
    xml = xml if xml is not None else to_cii(inv)
    return embed_facturx(render_pdf(inv), xml, title=f"Facture {inv.number}", author=inv.seller.name)
