"""Tests for the live-run evaluation CSV exporter and honest scorer."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from app.domain.run_snapshot import RunSnapshot
from app.infrastructure.sqlite_repository import SqliteRunRepository
from app.schemas import (
    Claim,
    ClaimType,
    EvidenceGrade,
    EvidenceRecord,
    PriceRange,
    ProductIntake,
    RunStatus,
    SourceSnapshot,
    VerificationStatus,
)
from scripts.eval_export import export_eval_rows, write_eval_csv
from scripts.eval_score import read_eval_csv, score_eval_rows


def test_export_and_score_eval_sheet_honestly(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path}/eval.db"
    repo = SqliteRunRepository(db_url)
    now = datetime.now(timezone.utc)
    snapshot = RunSnapshot(
        id="run-eval-1",
        owner_id="user-1",
        intake=ProductIntake(
            product_name="EvalTool",
            product_description="Tool used to verify live-run evaluation export.",
            target_customer="Founders",
            region="India",
            price_range=PriceRange(minimum=100, maximum=500, currency="INR"),
        ),
        created_at=now,
        updated_at=now,
        status=RunStatus.PARTIAL,
        market_definition="SaaS",
        sources=[
            SourceSnapshot(
                id="src-1",
                title="Industry Study",
                url="https://example.com/study",
                publisher="Example",
                retrieval_date=now,
                content_hash="h1",
                provider="offline",
            )
        ],
        claims=[
            Claim(
                id="c-ver-1", stable_key="k1", text="Market grew 20%.", subject="SaaS",
                attribute="growth", region="India", year=2025,
                claim_type=ClaimType.SOURCE_REPORTED_FACT, source_ids=["src-1"],
                evidence_ids=["ev-1"], independence_group="Example",
                verification_status=VerificationStatus.VERIFIED, evidence_grade=EvidenceGrade.B,
            ),
            Claim(
                id="c-ver-2", stable_key="k2", text="Demand rising.", subject="SaaS",
                attribute="demand", region="India", year=2025,
                claim_type=ClaimType.SOURCE_REPORTED_FACT, source_ids=["src-1"],
                evidence_ids=["ev-2"], independence_group="Example",
                verification_status=VerificationStatus.VERIFIED, evidence_grade=EvidenceGrade.C,
            ),
            Claim(
                id="c-unv", stable_key="k3", text="Unverified claim.", subject="SaaS",
                attribute="noise", region="India", year=2025,
                claim_type=ClaimType.INFERENCE, source_ids=["src-1"],
                independence_group="Example", verification_status=VerificationStatus.UNCHECKED,
            ),
        ],
        evidence=[
            EvidenceRecord(id="ev-1", claim_id="c-ver-1", source_id="src-1", excerpt="Market grew 20%.", relation="supports", excerpt_match="exact"),
            EvidenceRecord(id="ev-2", claim_id="c-ver-2", source_id="src-1", excerpt="Demand rising.", relation="supports", excerpt_match="exact"),
        ],
    )
    asyncio.run(repo.create(snapshot))

    rows = export_eval_rows(db_url, max_runs=5, claims_per_run=10, seed=7)
    assert len(rows) == 2
    assert {row["claim_id"] for row in rows} == {"c-ver-1", "c-ver-2"}
    assert all(row["human_label"] == "" for row in rows)

    csv_path = tmp_path / "sheet.csv"
    write_eval_csv(rows, csv_path)
    loaded = read_eval_csv(csv_path)
    ungraded = score_eval_rows(loaded)
    assert ungraded["graded_rows"] == 0
    assert ungraded["ungraded_rows"] == 2
    assert ungraded["citation_accuracy"] is None
    assert ungraded["partial_run_rate"] == 1.0

    loaded[0]["human_label"] = "supported"
    loaded[1]["human_label"] = "unsupported"
    scored = score_eval_rows(loaded)
    assert scored["graded_rows"] == 2
    assert scored["citation_accuracy"] == 0.5
    assert scored["unsupported_rate"] == 0.5


def test_export_errors_cleanly_on_missing_db_or_empty_schema(tmp_path: Path) -> None:
    import pytest

    missing = tmp_path / "does_not_exist.db"
    with pytest.raises(FileNotFoundError, match="does not exist yet"):
        export_eval_rows(f"sqlite:///{missing}")
    # Must not create an empty stray SQLite file.
    assert not missing.exists()

    empty = tmp_path / "empty.db"
    empty.touch()
    with pytest.raises(LookupError, match="no 'runs' table"):
        export_eval_rows(f"sqlite:///{empty}")
