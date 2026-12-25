"""Unit and HTTP integration tests for FR-16 run comparison."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.research.comparison import SameRunComparisonError, compare_runs
from app.schemas import (
    Claim,
    ClaimType,
    DimensionRating,
    EvidenceGrade,
    FeasibilityDimension,
    MarketDefinitionProposal,
    PriceRange,
    ProductIntake,
    ReportArtifact,
    ReportSection,
    RunDetail,
    RunStatus,
    SourceSnapshot,
    VerificationStatus,
)


def _detail(
    run_id: str,
    *,
    status: RunStatus = RunStatus.COMPLETED,
    claims: list[Claim] | None = None,
    sources: list[SourceSnapshot] | None = None,
    overall: DimensionRating = DimensionRating.MIXED,
    sections: list[ReportSection] | None = None,
) -> RunDetail:
    now = datetime.now(timezone.utc)
    report = (
        ReportArtifact(
            title=f"Report {run_id}",
            executive_summary="Summary",
            overall_rating=overall,
            recommendation="Verify more.",
            market_summary="Market",
            sections=sections
            or [
                ReportSection(
                    dimension=FeasibilityDimension.MARKET_SIZE_AND_GROWTH,
                    rating=overall,
                    explanation="Based on verified claims.",
                )
            ],
            is_partial=status is RunStatus.PARTIAL,
            generated_at=now,
        )
        if status in {RunStatus.COMPLETED, RunStatus.PARTIAL}
        else None
    )
    return RunDetail(
        id=run_id,
        status=status,
        product_name="Demo",
        region="India",
        market_definition="SaaS",
        created_at=now,
        updated_at=now,
        evidence_count=len(claims or []),
        report_available=report is not None,
        stages=[],
        intake=ProductIntake(
            product_name="Demo",
            product_description="B2B analytics tool for Indian SMEs.",
            target_customer="SMEs",
            region="India",
            price_range=PriceRange(minimum=100, maximum=1000, currency="INR"),
        ),
        proposed_market_definition=MarketDefinitionProposal(category="SaaS", included_boundaries="India SaaS"),
        confirmed_market_definition=MarketDefinitionProposal(category="SaaS", included_boundaries="India SaaS"),
        claims=claims or [],
        sources=sources or [],
        report=report,
    )


def test_compare_runs_diffs_verified_claims_and_dimensions() -> None:
    now = datetime.now(timezone.utc)
    src_a = SourceSnapshot(
        id="src-a", title="Report A", url="https://a.example", publisher="A",
        retrieval_date=now, content_hash="h1", provider="offline",
    )
    src_b = SourceSnapshot(
        id="src-b", title="Report B", url="https://b.example", publisher="B",
        retrieval_date=now, content_hash="h2", provider="offline",
    )
    base_claims = [
        Claim(
            id="c1", stable_key="source:src-a:111", text="Market size is $10B.",
            subject="SaaS", attribute="market_size", region="India", year=2025,
            value=10.0, unit="USD billion", claim_type=ClaimType.SOURCE_REPORTED_FACT,
            source_ids=["src-a"], independence_group="A",
            verification_status=VerificationStatus.VERIFIED, evidence_grade=EvidenceGrade.B,
        ),
        Claim(
            id="c2", stable_key="saas:dropped:2025:india", text="Dropped claim.",
            subject="SaaS", attribute="dropped", region="India", year=2025,
            claim_type=ClaimType.SOURCE_REPORTED_FACT, source_ids=["src-a"],
            independence_group="A", verification_status=VerificationStatus.VERIFIED,
            evidence_grade=EvidenceGrade.C,
        ),
        Claim(
            id="c3", stable_key="saas:unchecked:2025:india", text="Ignored unchecked.",
            subject="SaaS", attribute="unchecked", region="India", year=2025,
            claim_type=ClaimType.SOURCE_REPORTED_FACT, source_ids=["src-a"],
            independence_group="A", verification_status=VerificationStatus.UNCHECKED,
        ),
    ]
    target_claims = [
        Claim(
            id="c1b", stable_key="source:src-b:222", text="Market size is $12B.",
            subject="SaaS", attribute="market_size", region="India", year=2025,
            value=12.0, unit="USD billion", claim_type=ClaimType.SOURCE_REPORTED_FACT,
            source_ids=["src-b"], independence_group="B",
            verification_status=VerificationStatus.VERIFIED, evidence_grade=EvidenceGrade.A,
        ),
        Claim(
            id="c4", stable_key="saas:demand:2025:india", text="High adoption.",
            subject="SaaS", attribute="demand", region="India", year=2025,
            claim_type=ClaimType.SOURCE_REPORTED_FACT, source_ids=["src-b"],
            independence_group="B", verification_status=VerificationStatus.VERIFIED,
            evidence_grade=EvidenceGrade.B,
        ),
    ]
    base = _detail("run-1", claims=base_claims, sources=[src_a], overall=DimensionRating.MIXED)
    target = _detail(
        "run-2", status=RunStatus.PARTIAL, claims=target_claims, sources=[src_b],
        overall=DimensionRating.FAVOURABLE,
    )

    diff = compare_runs("proj-1", base, target)
    assert len(diff.changed_claims) == 1
    assert diff.changed_claims[0].numeric_conflict is True
    assert diff.changed_claims[0].base_value == 10.0
    assert diff.changed_claims[0].target_value == 12.0
    assert diff.changed_claims[0].base_source_url == "https://a.example"
    assert diff.changed_claims[0].target_source_url == "https://b.example"
    assert len(diff.added_claims) == 1
    assert diff.added_claims[0].attribute == "demand"
    assert len(diff.removed_claims) == 1
    assert diff.removed_claims[0].attribute == "dropped"
    assert diff.unchanged_claim_count == 0
    assert diff.dimension_diffs[0].changed is True
    assert diff.base_overall_rating is DimensionRating.MIXED
    assert diff.target_overall_rating is DimensionRating.FAVOURABLE
    assert any("partial" in warning for warning in diff.warnings)


def test_compare_runs_rejects_same_run() -> None:
    run = _detail("run-same")
    with pytest.raises(SameRunComparisonError):
        compare_runs("proj-1", run, run)


def test_compare_runs_http_isolation_and_errors(tmp_path) -> None:
    app = create_app(settings=Settings.from_env({
        "DATABASE_URL": f"sqlite:///{tmp_path}/compare.db",
        "AUTH_SECRET": "compare-test-secret-compare-test-secret",
    }))
    client = TestClient(app)
    alice = client.post("/auth/register", json={"email": "alice@example.com", "password": "password123"}).json()
    bob = client.post("/auth/register", json={"email": "bob@example.com", "password": "password123"}).json()
    ah = {"Authorization": f"Bearer {alice['token']}"}
    bh = {"Authorization": f"Bearer {bob['token']}"}

    profile = {
        "productName": "CompareTool",
        "productDescription": "A product for testing FR-16 run comparison.",
        "targetCustomer": "Analysts",
        "region": "India",
        "priceRange": {"minimum": 200, "maximum": 900, "currency": "INR"},
    }
    project = client.post("/projects", json={"name": "P1", "productProfile": profile}, headers=ah).json()
    run1 = client.post(f"/projects/{project['id']}/research", json={"objective": "First"}, headers=ah).json()
    run2 = client.post(f"/projects/{project['id']}/research", json={"objective": "Second"}, headers=ah).json()

    same = client.get(
        f"/projects/{project['id']}/research/compare",
        params={"base": run1["id"], "target": run1["id"]},
        headers=ah,
    )
    assert same.status_code == 422
    assert same.json()["error"]["code"] == "same_run_comparison"

    foreign = client.get(
        f"/projects/{project['id']}/research/compare",
        params={"base": run1["id"], "target": run2["id"]},
        headers=bh,
    )
    assert foreign.status_code == 404

    ok = client.get(
        f"/projects/{project['id']}/research/compare",
        params={"base": run1["id"], "target": run2["id"]},
        headers=ah,
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["projectId"] == project["id"]
    assert body["baseRunId"] == run1["id"]
    assert body["targetRunId"] == run2["id"]
    assert len(body["warnings"]) == 2  # both awaiting confirmation
    client.close()
