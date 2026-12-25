"""Layout and styling for SiteTwin AI reports: colours, type, tables and the page frame.

Nothing in this file knows about a project or a run. Change the look of every report here.
"""

from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import TableStyle

PAGE = A4
MARGIN_X = 18 * mm
MARGIN_TOP = 22 * mm
MARGIN_BOTTOM = 18 * mm
CONTENT_WIDTH = PAGE[0] - 2 * MARGIN_X

FOREST = colors.HexColor("#1d3b32")
GREEN = colors.HexColor("#2f6b52")
GREEN_SOFT = colors.HexColor("#e6efe8")
CREAM = colors.HexColor("#f1f0e9")
PAPER = colors.HexColor("#faf9f4")
INK = colors.HexColor("#1e2622")
MUTED = colors.HexColor("#6f766f")
LINE = colors.HexColor("#d9d8cf")
WARN = colors.HexColor("#b05a26")
WARN_SOFT = colors.HexColor("#fbf1e7")

_base = getSampleStyleSheet()

STYLES = {
    "cover_kicker": ParagraphStyle("cover_kicker", fontName="Helvetica-Bold", fontSize=9, textColor=colors.HexColor("#bfe0ce"), leading=12, spaceAfter=10),
    "cover_title": ParagraphStyle("cover_title", fontName="Helvetica-Bold", fontSize=28, leading=33, textColor=colors.white, spaceAfter=8),
    "cover_sub": ParagraphStyle("cover_sub", fontName="Helvetica", fontSize=13, leading=18, textColor=colors.HexColor("#d7e6dc")),
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=FOREST, spaceBefore=4, spaceAfter=7),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=GREEN, spaceBefore=8, spaceAfter=4),
    "body": ParagraphStyle("body", parent=_base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK, alignment=TA_LEFT, spaceAfter=5),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8, leading=10.5, textColor=MUTED),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8.3, leading=10.5, textColor=INK),
    "cell_bold": ParagraphStyle("cell_bold", fontName="Helvetica-Bold", fontSize=8.3, leading=10.5, textColor=INK),
    "kpi_value": ParagraphStyle("kpi_value", fontName="Helvetica-Bold", fontSize=17, leading=20, textColor=FOREST),
    "kpi_label": ParagraphStyle("kpi_label", fontName="Helvetica", fontSize=7.8, leading=10, textColor=MUTED),
    "callout": ParagraphStyle("callout", fontName="Helvetica", fontSize=9, leading=12.5, textColor=INK),
    "caption": ParagraphStyle("caption", fontName="Helvetica-Oblique", fontSize=8, leading=10.5, textColor=MUTED, spaceBefore=3, spaceAfter=8),
}


def data_table_style(header: bool = True) -> TableStyle:
    """Professional, light table: green header row, hairline rows, cream banding."""
    commands = [
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.3),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        commands += [
            ("BACKGROUND", (0, 0), (-1, 0), FOREST),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PAPER]),
        ]
    return TableStyle(commands)


def key_value_style() -> TableStyle:
    return TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (0, -1), GREEN_SOFT),
        ("TEXTCOLOR", (0, 0), (0, -1), FOREST),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ])


def draw_page_frame(canvas, doc, *, project_label: str, report_id: str) -> None:
    """Header band, footer with the report id and the page number, on every page after the cover."""
    width, height = PAGE
    canvas.saveState()
    canvas.setFillColor(FOREST)
    canvas.rect(0, height - 12 * mm, width, 12 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(MARGIN_X, height - 7.8 * mm, "SiteTwin AI")
    canvas.setFont("Helvetica", 8.5)
    canvas.drawRightString(width - MARGIN_X, height - 7.8 * mm, f"Construction Deviation Analysis Report  ·  {project_label}")
    canvas.setStrokeColor(LINE)
    canvas.line(MARGIN_X, 12 * mm, width - MARGIN_X, 12 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(MARGIN_X, 8 * mm, f"Report {report_id}  ·  measured values from the SiteTwin AI processing modules")
    canvas.drawRightString(width - MARGIN_X, 8 * mm, f"Page {doc.page}")
    canvas.restoreState()


def draw_cover(canvas, doc) -> None:
    """Forest-green cover band with a cream lower half."""
    width, height = PAGE
    canvas.saveState()
    canvas.setFillColor(CREAM)
    canvas.rect(0, 0, width, height, stroke=0, fill=1)
    canvas.setFillColor(FOREST)
    canvas.rect(0, height * 0.42, width, height * 0.58, stroke=0, fill=1)
    canvas.setFillColor(GREEN)
    canvas.rect(0, height * 0.42, width, 3 * mm, stroke=0, fill=1)
    canvas.restoreState()
