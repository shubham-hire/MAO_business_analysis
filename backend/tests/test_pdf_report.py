"""Unit tests for deterministic PDF report rendering."""

from __future__ import annotations

from datetime import datetime, timezone

from app.orchestration.pdf_report import render_report_pdf
from app.schemas import (
    AssessmentArtifact,
    AssessmentItem,
    CustomerVoiceTheme,
    DimensionRating,
    FeasibilityDimension,
    ReportArtifact,
    ReportCitation,
    ReportSection,
)


def pdf_text(pdf_bytes: bytes) -> str:
    import io
    import re

    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    raw = "\n".join(page.extract_text() or "" for page in reader.pages)
    # Paragraph wrapping and bullet glyphs vary between extractors; collapse
    # all whitespace so assertions can match natural sentences.
    return re.sub(r"\s+", " ", raw)


def report(**overrides) -> ReportArtifact:
    values = dict(
        title="Local delivery marketplace market feasibility report",
        executive_summary="Assessment used one verified claim. The run retained 2 source(s).",
        overall_rating=DimensionRating.MIXED,
        recommendation="Proceed with caution: evidence is split across dimensions.",
        market_summary="Local delivery market",
        sections=[
            ReportSection(
                dimension=FeasibilityDimension.CUSTOMER_DEMAND,
                rating=DimensionRating.FAVOURABLE,
                explanation="One supporting verified claim.",
                citations=[ReportCitation(
                    claim_id="claim-1", evidence_id="evidence-1", source_id="source-1",
                    source_title="Market note", url="https://example.com/market",
                    excerpt="Independent retailers reported repeat delivery demand.",
                    relation="supports",
                )],
                data_gaps=[],
            ),
            ReportSection(
                dimension=FeasibilityDimension.COMPETITIVE_INTENSITY,
                rating=DimensionRating.INSUFFICIENT_EVIDENCE,
                explanation="No verified claims.",
                citations=[],
                data_gaps=["Collect competitor research."],
            ),
        ],
        voice_themes=[CustomerVoiceTheme(
            theme="pricing concerns", mention_count=2, sample_size=3, sentiment="negative",
        )],
        warnings=["A provider failed."],
        data_gaps=["Collect competitor research."],
        is_partial=True,
        disclaimer="This report covers market feasibility only. It is decision support, not a decision.",
        generated_at=datetime(2026, 10, 26, 12, 0, tzinfo=timezone.utc),
    )
    values.update(overrides)
    return ReportArtifact(**values)


def test_pdf_is_valid_and_carries_the_headline_content() -> None:
    pdf_bytes = render_report_pdf(report())

    assert pdf_bytes[:5] == b"%PDF-"
    text = pdf_text(pdf_bytes)
    assert "Local delivery marketplace market feasibility report" in text
    assert "Overall rating" in text and "mixed" in text
    assert "Partial report" in text
    assert "Executive summary" in text
    assert "Proceed with caution" in text


def test_pdf_contains_sections_citations_and_voice_themes() -> None:
    pdf_bytes = render_report_pdf(report())
    text = pdf_text(pdf_bytes)

    assert "Customer demand signals" in text
    assert "favourable" in text
    assert "Competitive intensity" in text
    assert "insufficient evidence" in text
    assert "Independent retailers reported repeat delivery demand." in text
    assert "pricing concerns" in text
    assert "2 of 3 sources" in text
    assert "Collect competitor research." in text
    assert "decision support" in text
    # Citation URLs are link annotations, not text runs.
    assert citation_uris(pdf_bytes) == {"https://example.com/market"}


def citation_uris(pdf_bytes: bytes) -> set[str]:
    import io

    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    uris: set[str] = set()
    for page in reader.pages:
        for annotation in page.get("/Annots") or []:
            action = annotation.get_object().get("/A")
            if action and action.get("/URI"):
                uris.add(str(action["/URI"]))
    return uris


def test_pdf_escapes_markup_in_claim_text() -> None:
    dangerous = report(
        executive_summary="Growth <script>alert('x')</script> & restructuring",
        sections=[ReportSection(
            dimension=FeasibilityDimension.MARKET_SIZE_AND_GROWTH,
            rating=DimensionRating.FAVOURABLE,
            explanation="Size grew 20% & accelerated.",
            citations=[],
            data_gaps=[],
        )],
    )

    pdf_bytes = render_report_pdf(dangerous)

    assert pdf_bytes[:5] == b"%PDF-"  # rendering survived the markup
    text = pdf_text(pdf_bytes)
    assert "alert" in text  # content preserved as text, not executed markup


def test_pdf_renders_minimal_report_without_optional_sections() -> None:
    minimal = report(
        voice_themes=[], warnings=[], data_gaps=[],
        sections=[ReportSection(
            dimension=FeasibilityDimension.EVIDENCE_CONFIDENCE,
            rating=DimensionRating.INSUFFICIENT_EVIDENCE,
            explanation="No verified claims.",
            citations=[], data_gaps=[],
        )],
        is_partial=False,
    )

    pdf_bytes = render_report_pdf(minimal)

    assert pdf_bytes[:5] == b"%PDF-"
    text = pdf_text(pdf_bytes)
    assert "Complete report" in text
    assert "Customer voice" not in text
    assert "Warnings" not in text
