"""Score a human-graded live-run evaluation CSV honestly (no assumed labels).

Usage (from backend/):
  python scripts/eval_score.py --input eval_sheet.csv [--database-url sqlite:///./runs.db] [--json-out report.json]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

VALID_LABELS = frozenset({"supported", "partial", "unsupported"})


def score_eval_rows(rows: list[dict[str, str]]) -> dict[str, Any]:
    """Compute honest citation accuracy and run-health metrics from graded rows."""
    counts = {"supported": 0, "partial": 0, "unsupported": 0}
    ungraded = 0
    invalid = 0
    runs: dict[str, bool] = {}

    for row in rows:
        run_id = (row.get("run_id") or "").strip()
        if run_id:
            runs[run_id] = runs.get(run_id, False) or (row.get("is_partial") or "").strip().lower() == "true"
        label = (row.get("human_label") or "").strip().lower()
        if not label:
            ungraded += 1
        elif label in VALID_LABELS:
            counts[label] += 1
        else:
            invalid += 1

    graded = sum(counts.values())
    partial_runs = sum(1 for is_partial in runs.values() if is_partial)
    unique_runs = len(runs)

    return {
        "total_rows": len(rows),
        "graded_rows": graded,
        "ungraded_rows": ungraded,
        "invalid_labels": invalid,
        "counts": counts,
        "citation_accuracy": round(counts["supported"] / graded, 4) if graded else None,
        "supported_or_partial_rate": round((counts["supported"] + counts["partial"]) / graded, 4) if graded else None,
        "unsupported_rate": round(counts["unsupported"] / graded, 4) if graded else None,
        "unique_runs": unique_runs,
        "partial_runs": partial_runs,
        "partial_run_rate": round(partial_runs / unique_runs, 4) if unique_runs else None,
    }


def load_stage_durations(database_url: str, run_ids: set[str]) -> dict[str, float]:
    """Return average recorded stage durations (ms) from run_metrics if present."""
    if not run_ids or database_url == "memory":
        return {}
    from app.infrastructure.metadata import build_engine, run_metrics_table

    engine = build_engine(database_url)
    buckets: dict[str, list[float]] = defaultdict(list)
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                select(run_metrics_table.c.stage, run_metrics_table.c.duration_ms).where(
                    run_metrics_table.c.run_id.in_(sorted(run_ids))
                )
            ).all()
        for stage, duration_ms in rows:
            if duration_ms is not None:
                buckets[stage].append(float(duration_ms))
    finally:
        engine.dispose()
    return {stage: round(sum(values) / len(values), 2) for stage, values in sorted(buckets.items())}


def read_eval_csv(input_path: Path) -> list[dict[str, str]]:
    with input_path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    parser = argparse.ArgumentParser(description="Score a human-graded live-run evaluation CSV.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--database-url", default="")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()

    rows = read_eval_csv(Path(args.input))
    summary = score_eval_rows(rows)
    if args.database_url:
        run_ids = {(row.get("run_id") or "").strip() for row in rows if (row.get("run_id") or "").strip()}
        summary["avg_stage_duration_ms"] = load_stage_durations(args.database_url, run_ids)

    rendered = json.dumps(summary, indent=2)
    print(rendered)
    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
