"""Repeatable end-to-end smoke check against a live backend / Compose stack.

Usage (from backend/):
  python scripts/smoke_compose.py --api-url http://localhost:8000 [--admin-email ... --admin-password ...]
"""

from __future__ import annotations

import argparse
import json
import time
import uuid
from typing import Any

import httpx

TERMINAL_STATUSES = frozenset({"completed", "partial", "failed", "cancelled"})


def _expect(response: httpx.Response, expected: set[int], step: str) -> Any:
    if response.status_code not in expected:
        raise RuntimeError(f"{step} failed: HTTP {response.status_code} {response.text[:300]}")
    if response.headers.get("content-type", "").startswith("application/json"):
        return response.json()
    return response.text


def _wait_for_run(
    client: httpx.Client,
    project_id: str,
    run_id: str,
    headers: dict[str, str],
    timeout_seconds: float,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        detail = _expect(
            client.get(f"/projects/{project_id}/research/{run_id}", headers=headers),
            {200},
            "poll research run",
        )
        if detail["status"] in TERMINAL_STATUSES:
            return detail
        time.sleep(0.5)
    raise RuntimeError(f"Run {run_id} did not reach a terminal status within {timeout_seconds}s.")


def run_smoke(
    client: httpx.Client,
    *,
    timeout_seconds: float = 60.0,
    admin_email: str | None = None,
    admin_password: str | None = None,
) -> dict[str, Any]:
    """Run the full offline/live smoke journey and return a structured summary."""
    results: dict[str, Any] = {}

    healthz = _expect(client.get("/healthz"), {200}, "GET /healthz")
    readyz = _expect(client.get("/readyz"), {200}, "GET /readyz")
    results["healthz"] = healthz
    results["readyz"] = readyz

    email = f"smoke-{uuid.uuid4().hex[:8]}@example.com"
    auth = _expect(
        client.post("/auth/register", json={"email": email, "password": "smoke-password-123"}),
        {201},
        "POST /auth/register",
    )
    headers = {"Authorization": f"Bearer {auth['token']}"}

    project = _expect(
        client.post(
            "/projects",
            headers=headers,
            json={
                "name": "Smoke Test Project",
                "productProfile": {
                    "productName": "Smoke Test Product",
                    "productDescription": "End-to-end verification product for Compose smoke testing.",
                    "targetCustomer": "Operations leads",
                    "region": "India",
                    "priceRange": {"minimum": 100, "maximum": 500, "currency": "INR"},
                },
            },
        ),
        {201},
        "POST /projects",
    )
    project_id = project["id"]
    results["project_id"] = project_id

    run1 = _expect(
        client.post(f"/projects/{project_id}/research", headers=headers, json={"objective": "Smoke run 1"}),
        {201},
        "create research draft 1",
    )
    _expect(
        client.post(f"/projects/{project_id}/research/{run1['id']}/confirm", headers=headers),
        {202},
        "confirm research draft 1",
    )
    run1_final = _wait_for_run(client, project_id, run1["id"], headers, timeout_seconds)
    results["run1_status"] = run1_final["status"]

    with client.stream(
        "GET",
        f"/projects/{project_id}/research/{run1['id']}/events/stream",
        headers=headers,
    ) as stream:
        body = "".join(stream.iter_text())
        if stream.status_code != 200 or "event: done" not in body:
            raise RuntimeError("SSE stream did not close with event: done.")
    results["sse_done"] = True

    run2 = _expect(
        client.post(f"/projects/{project_id}/research", headers=headers, json={"objective": "Smoke run 2"}),
        {201},
        "create research draft 2",
    )
    _expect(
        client.post(f"/projects/{project_id}/research/{run2['id']}/confirm", headers=headers),
        {202},
        "confirm research draft 2",
    )
    run2_final = _wait_for_run(client, project_id, run2["id"], headers, timeout_seconds)
    results["run2_status"] = run2_final["status"]

    compare = _expect(
        client.get(
            f"/projects/{project_id}/research/compare",
            headers=headers,
            params={"base": run1["id"], "target": run2["id"]},
        ),
        {200},
        "GET /research/compare",
    )
    results["compare_summary"] = compare["summary"]

    dashboard = _expect(
        client.post(f"/projects/{project_id}/dashboard", headers=headers, json={"runId": run2["id"]}),
        {201},
        "POST /dashboard",
    )
    first_section = dashboard["currentVersion"]["document"]["sections"][0]["id"]
    edited = _expect(
        client.post(
            f"/projects/{project_id}/dashboard/edits",
            headers=headers,
            json={
                "baseVersionNumber": dashboard["currentVersionNumber"],
                "summary": "Smoke pin comparison",
                "ops": [
                    {
                        "op": "add_widget",
                        "sectionId": first_section,
                        "widget": {
                            "id": "smoke_cmp",
                            "kind": "run_comparison",
                            "title": "Smoke delta",
                            "baseRunId": run1["id"],
                            "runId": run2["id"],
                        },
                    }
                ],
            },
        ),
        {200},
        "POST /dashboard/edits (pin run_comparison)",
    )
    rolled = _expect(
        client.post(
            f"/projects/{project_id}/dashboard/rollback",
            headers=headers,
            json={"versionNumber": 1},
        ),
        {200},
        "POST /dashboard/rollback",
    )
    results["dashboard_versions"] = [dashboard["currentVersionNumber"], edited["currentVersionNumber"], rolled["currentVersionNumber"]]

    audit = _expect(
        client.get(f"/projects/{project_id}/audit-logs", headers=headers),
        {200},
        "GET /projects/{id}/audit-logs",
    )
    results["project_audit_events"] = len(audit)

    if admin_email and admin_password:
        admin_auth = _expect(
            client.post("/auth/login", json={"email": admin_email, "password": admin_password}),
            {200},
            "admin login",
        )
        ah = {"Authorization": f"Bearer {admin_auth['token']}"}
        results["admin_health"] = _expect(client.get("/admin/health", headers=ah), {200}, "GET /admin/health")
        results["admin_usage"] = _expect(client.get("/admin/usage", headers=ah), {200}, "GET /admin/usage")
        metrics_text = _expect(client.get("/metrics", headers=ah), {200}, "GET /metrics")
        results["metrics_has_queue_depth"] = "queue_depth" in str(metrics_text)
        results["metrics_has_runs_total"] = "runs_total" in str(metrics_text)

    results["ok"] = True
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke-test a live Tracer API / Compose stack.")
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--request-timeout", type=float, default=45.0)
    parser.add_argument("--admin-email", default="")
    parser.add_argument("--admin-password", default="")
    args = parser.parse_args()

    with httpx.Client(base_url=args.api_url.rstrip("/"), timeout=args.request_timeout) as client:
        summary = run_smoke(
            client,
            timeout_seconds=args.timeout,
            admin_email=args.admin_email or None,
            admin_password=args.admin_password or None,
        )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
