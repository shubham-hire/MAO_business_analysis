"""Export sampled verified claims from real persisted runs into a human grading CSV.

Usage (from backend/):
  python scripts/eval_export.py --database-url sqlite:///./runs.db --output eval_sheet.csv
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import sys
from pathlib import Path

from sqlalchemy import inspect, select

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.infrastructure.metadata import build_engine, runs_table
from app.infrastructure.sqlite_repository import load_run
from app.schemas import RunStatus, VerificationStatus

CSV_COLUMNS = [
    "run_id",
    "run_status",
    "is_partial",
    "claim_id",
    "subject",
    "attribute",
    "evidence_grade",
    "claim_text",
    "source_title",
    "source_url",
    "publisher",
    "excerpt",
    "human_label",
    "notes",
]


def _sqlite_file_path(database_url: str) -> Path | None:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return None
    raw = database_url[len(prefix) :]
    if not raw or raw == ":memory:":
        return None
    return Path(raw)


def export_eval_rows(
    database_url: str,
    *,
    max_runs: int = 10,
    claims_per_run: int = 5,
    seed: int = 42,
) -> list[dict[str, str]]:
    """Deterministically sample verified claims from completed/partial runs."""
    sqlite_path = _sqlite_file_path(database_url)
    if sqlite_path is not None and not sqlite_path.exists():
        raise FileNotFoundError(
            f"SQLite database '{sqlite_path}' does not exist yet. "
            "Run the backend with DATABASE_URL=sqlite:///./runs.db (or pass your PostgreSQL DATABASE_URL) first."
        )
    engine = build_engine(database_url)
    try:
        if not inspect(engine).has_table(runs_table.name):
            raise LookupError(
                f"Database '{database_url}' has no 'runs' table yet. "
                "Start the backend against this database (or run 'alembic upgrade head') and complete at least one run."
            )
        with engine.connect() as connection:
            raw_rows = connection.execute(select(runs_table.c.snapshot)).all()
    finally:
        engine.dispose()

    snapshots = []
    for (raw_snapshot,) in raw_rows:
        snapshot = load_run(raw_snapshot)
        if snapshot.status in {RunStatus.COMPLETED, RunStatus.PARTIAL}:
            snapshots.append(snapshot)
    snapshots.sort(key=lambda item: item.created_at, reverse=True)
    snapshots = snapshots[: max(1, max_runs)]

    rng = random.Random(seed)
    output: list[dict[str, str]] = []
    for snapshot in snapshots:
        sources = {source.id: source for source in snapshot.sources}
        evidence_by_claim = {}
        for record in snapshot.evidence:
            evidence_by_claim.setdefault(record.claim_id, record)
        verified = [
            claim for claim in snapshot.claims
            if claim.verification_status is VerificationStatus.VERIFIED
        ]
        if len(verified) > claims_per_run:
            verified = rng.sample(verified, claims_per_run)
        is_partial = snapshot.status is RunStatus.PARTIAL or bool(
            snapshot.report and snapshot.report.is_partial
        )
        for claim in verified:
            record = evidence_by_claim.get(claim.id)
            source = sources.get(record.source_id) if record else None
            output.append({
                "run_id": snapshot.id,
                "run_status": snapshot.status.value,
                "is_partial": "true" if is_partial else "false",
                "claim_id": claim.id,
                "subject": claim.subject,
                "attribute": claim.attribute,
                "evidence_grade": claim.evidence_grade.value if claim.evidence_grade else "",
                "claim_text": " ".join(claim.text.split()),
                "source_title": source.title if source else "",
                "source_url": source.url if source else "",
                "publisher": source.publisher if source else "",
                "excerpt": " ".join((record.excerpt if record else "").split()),
                "human_label": "",
                "notes": "",
            })
    return output


def write_eval_csv(rows: list[dict[str, str]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export verified claims from live runs for human grading.")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", "sqlite:///./runs.db"))
    parser.add_argument("--output", default="eval_sheet.csv")
    parser.add_argument("--max-runs", type=int, default=10)
    parser.add_argument("--claims-per-run", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.database_url == "memory":
        raise SystemExit("Pass a persistent DATABASE_URL (SQLite or PostgreSQL); 'memory' holds no saved runs.")
    try:
        rows = export_eval_rows(
            args.database_url,
            max_runs=args.max_runs,
            claims_per_run=args.claims_per_run,
            seed=args.seed,
        )
    except (FileNotFoundError, LookupError) as error:
        raise SystemExit(str(error)) from None
    output_path = Path(args.output)
    write_eval_csv(rows, output_path)
    print(f"Exported {len(rows)} claim row(s) to {output_path}. Fill human_label with: supported | partial | unsupported.")


if __name__ == "__main__":
    main()
