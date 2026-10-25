"""Render a ReportArtifact to PDF bytes with ReportLab.

Deterministic: the PDF contains exactly what the report artifact contains —
ratings, citations, data gaps and disclaimer — with no generated prose beyond
fixed labels. Citations are printed with their source URL so the printed
report stays traceable.
"""

from __future__ import annotations

import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.schemas import ReportArtifact

INK = colors.HexColor("#111111")
MUTED = colors.HexColor("#555555")
LINE = colors.HexColor("#cccccc")
RATING_HEX = {
    "favourable": "#1a7f4b",
    "mixed": "#9a6b00",
    "unfavourable": "#b3261e",
    "insufficient_evidence": "#555555",
}

DIMENSION_LABELS = {
    "market_size_and_growth": "Market size and growth",
    "competitive_intensity": "Competitive intensity",
    "pricing_viability": "Pricing viability",
    "customer_demand": "Customer demand signals",
    "differentiation_opportunity": "Differentiation opportunity",
    "market_access": "Market access",
    "evidence_confidence": "Evidence confidence",
}


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("Title", parent=base["Title"], fontSize=22, textColor=INK, spaceAfter=4),
        "subtitle": ParagraphStyle("Subtitle", parent=base["Normal"], fontSize=10, textColor=MUTED, spaceAfter=14),
        "h2": ParagraphStyle("H2", parent=base["Heading2"], fontSize=14, textColor=INK, spaceBefore=14, spaceAfter=6),
        "h3": ParagraphStyle("H3", parent=base["Heading3"], fontSize=11, textColor=INK, spaceBefore=8, spaceAfter=2),
        "body": ParagraphStyle("Body", parent=base["Normal"], fontSize=9.5, leading=14, textColor=INK),
        "muted": ParagraphStyle("Muted", parent=base["Normal"], fontSize=8.5, leading=12, textColor=MUTED),
        "quote": ParagraphStyle(
            "Quote", parent=base["Normal"], fontSize=8.5, leading=12, textColor=MUTED,
            leftIndent=8, borderPadding=4,
        ),
        "disclaimer": ParagraphStyle(
            "Disclaimer", parent=base["Normal"], fontSize=8, leading=11, textColor=MUTED, spaceBefore=10,
        ),
    }


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def render_report_pdf(report: ReportArtifact) -> bytes:
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=report.title,
    )
    styles = _styles()
    story: list = []

    story.append(Paragraph(_escape(report.title), styles["title"]))
    generated = report.generated_at.strftime("%d %B %Y, %H:%M UTC")
    partial = "Partial report — some stages finished with warnings" if report.is_partial else "Complete report"
    story.append(Paragraph(f"Generated {generated} · {partial}", styles["subtitle"]))

    rating_hex = RATING_HEX.get(report.overall_rating.value, "#555555")
    summary_rows = [
        [Paragraph("<b>Overall rating</b>", styles["body"]),
         Paragraph(f"<b><font color='{rating_hex}'>{report.overall_rating.value.replace('_', ' ')}</font></b>", styles["body"])],
        [Paragraph("<b>Market definition</b>", styles["body"]), Paragraph(_escape(report.market_summary), styles["body"])],
    ]
    summary = Table(summary_rows, colWidths=[45 * mm, 119 * mm])
    summary.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(summary)
    story.append(Spacer(1, 6))

    story.append(Paragraph("Executive summary", styles["h2"]))
    story.append(Paragraph(_escape(report.executive_summary), styles["body"]))
    story.append(Paragraph("Recommendation", styles["h2"]))
    story.append(Paragraph(_escape(report.recommendation), styles["body"]))

    if report.voice_themes:
        story.append(Paragraph("Customer voice", styles["h2"]))
        for theme in report.voice_themes:
            sentiment = f", {theme.sentiment}" if theme.sentiment != "unknown" else ""
            story.append(Paragraph(
                f"• {_escape(theme.theme)} — {theme.mention_count} of {theme.sample_size} sources{sentiment}",
                styles["body"],
            ))

    story.append(Paragraph("Feasibility dimensions", styles["h2"]))
    for section in report.sections:
        label = DIMENSION_LABELS.get(section.dimension.value, section.dimension.value.replace("_", " "))
        color_hex = RATING_HEX.get(section.rating.value, "#555555")
        heading = Paragraph(
            f"{_escape(label)}  —  <font color='{color_hex}'><b>{section.rating.value.replace('_', ' ')}</b></font>",
            styles["h3"],
        )
        block = [heading, Paragraph(_escape(section.explanation), styles["body"])]
        for citation in section.citations:
            block.append(Paragraph(
                f"· <a href='{_escape(citation.url)}'>{_escape(citation.source_title)}</a>"
                f" ({citation.relation}{f', grade {citation.evidence_grade.value}' if citation.evidence_grade else ''})",
                styles["muted"],
            ))
            block.append(Paragraph(f"— {_escape(citation.excerpt)}", styles["quote"]))
        for gap in section.data_gaps:
            block.append(Paragraph(f"Gap: {_escape(gap)}", styles["muted"]))
        story.append(KeepTogether(block))

    if report.data_gaps:
        story.append(Paragraph("Data gaps", styles["h2"]))
        for gap in report.data_gaps:
            story.append(Paragraph(f"• {_escape(gap)}", styles["body"]))

    if report.warnings:
        story.append(Paragraph("Warnings", styles["h2"]))
        for warning in report.warnings:
            story.append(Paragraph(f"• {_escape(warning)}", styles["muted"]))

    story.append(HRFlowable(width="100%", thickness=0.5, color=LINE, spaceBefore=12))
    story.append(Paragraph(_escape(report.disclaimer), styles["disclaimer"]))

    document.build(story)
    return buffer.getvalue()
