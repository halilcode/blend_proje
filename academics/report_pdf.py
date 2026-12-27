from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _

def fmt(value):
    return f"{value:.1f}" if value is not None else _("Unavailable")


def render_pdf(title, subtitle, context, sections):
    import reportlab
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.graphics.shapes import Drawing, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    output = BytesIO()
    fonts = Path(reportlab.__file__).with_name("fonts")
    for name, file in (("OutcomiaText", "Vera.ttf"), ("OutcomiaBold", "VeraBd.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
    styles = getSampleStyleSheet()
    for name in ("Title", "Heading2", "Heading3", "Normal"):
        styles[name].fontName = "OutcomiaText" if name == "Normal" else "OutcomiaBold"
    navy, teal, border = [colors.HexColor(value) for value in ("#172238", "#08766d", "#dce4eb")]
    light = colors.HexColor("#edf7f6")
    story = [
        Paragraph("OUTCOMIA", styles["Heading3"]), Paragraph(escape(title), styles["Title"]),
        Paragraph(escape(subtitle), styles["Normal"]), Paragraph(escape(context), styles["Normal"]),
        Paragraph(timezone.localdate().isoformat(), styles["Normal"]), Spacer(1, 12),
    ]

    def chart(points):
        drawing = Drawing(450, len(points) * 17 + 9)
        for index, (label, value) in enumerate(points):
            y = drawing.height - (index + 1) * 17
            drawing.add(String(0, y + 2, label[:27], fillColor=navy, fontSize=9, fontName="OutcomiaText"))
            drawing.add(Rect(145, y, 233, 8, fillColor=border, strokeColor=None))
            if value is not None:
                drawing.add(Rect(145, y, float(value) * 2.33, 8, fillColor=teal, strokeColor=None))
            drawing.add(String(387, y + 1, fmt(value), fillColor=navy, fontSize=9, fontName="OutcomiaText"))
        return drawing

    def page_number(canvas, doc):
        canvas.setStrokeColor(border)
        canvas.line(54, 36, A4[0] - 54, 36)
        canvas.setFont("OutcomiaText", 9)
        canvas.setFillColor(navy)
        canvas.drawString(54, 23, "Outcomia / " + title)
        canvas.drawRightString(A4[0] - 54, 23, str(doc.page))

    for heading, labels, rows, note, points in sections:
        story.append(Paragraph(escape(heading), styles["Heading2"]))
        if note:
            story.append(Paragraph(escape(note), styles["Normal"]))
            story.append(Spacer(1, 7))
        if points:
            story.extend([chart(points[:11]), Spacer(1, 5)])
        if not rows:
            story.append(Paragraph(_("No records in this scope."), styles["Normal"]))
            continue
        header_style = styles["Normal"].clone("outcomia_header", textColor=colors.white, fontSize=8, leading=10)
        cell_style = styles["Normal"].clone("outcomia_cell", fontSize=9, leading=12)
        body = [[Paragraph(escape(str(cell)), cell_style) for cell in row] for row in rows]
        table = Table([[Paragraph(escape(label), header_style) for label in labels], *body],
                      colWidths=[465 / len(labels)] * len(labels), repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light]),
            ("LINEBELOW", (0, 1), (-1, -1), .35, border),
        ]))
        story.extend([table, Spacer(1, 10)])
    SimpleDocTemplate(output, title=title, author="Outcomia", pagesize=A4, leftMargin=54, rightMargin=54,
                      topMargin=44, bottomMargin=52).build(story, onFirstPage=page_number, onLaterPages=page_number)
    return HttpResponse(output.getvalue(), content_type="application/pdf",
                        headers={"Cache-Control": "private, no-store", "Content-Disposition": 'attachment; filename="outcomia-report.pdf"'})


def score_section(title, label, rows, note, show_chart=True):
    return (title, [label, _("Score / 100"), _("Evidence")],
            [(name, fmt(value), evidence) for name, value, evidence in rows],
            note, [(name, value) for name, value, _ in rows] if show_chart else [])
