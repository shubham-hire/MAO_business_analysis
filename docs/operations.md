# Operations (Milestone 4)

Local stack: `docker compose up --build` starts PostgreSQL 16, Redis 7, the API,
a durable worker process, and the frontend.

## Endpoints

| Path | Purpose | Auth |
|---|---|---|
| `/healthz` | Liveness | none |
| `/readyz` | Database + Redis readiness (`503` when degraded) | none |
| `/metrics` | Prometheus text metrics | admin |
| `/admin/health` | Dependency + worker mode summary | admin |
| `/admin/usage` | Users, pending approvals, run/audit counts | admin |
| `/admin/audit-logs` | Append-only audit query | admin |
| `/projects/{id}/audit-logs` | Project-scoped own audit events | owner |

## Metrics

`runs_total{status}`, `run_duration_seconds{stage}`, `stage_failures_total{stage}`,
`rate_limit_rejections_total{bucket}`, `audit_events_total{action}`,
`queue_depth{queue}`.

## Stage telemetry and cost honesty

`run_metrics` stores one row per pipeline stage with duration, query count,
model-call count, optional token count, error code and an estimated cost.
`cost_basis` is `not_measured` unless `COST_ESTIMATE_ENABLED=true` and
`TAVILY_SEARCH_COST_INR` is explicitly configured; estimates are never presented
as billed spend.

## Logging

`JSON_LOGS=true` switches to `RedactingJSONFormatter`, which redacts keys
matching password/token/secret/API key/authorization and bounds free text.
Never log raw provider responses or request bodies containing secrets.

## Backups and retention

- PostgreSQL: schedule `pg_dump -Fc tracer > backup-$(date +%F).dump` on the
  `postgres` service and verify restore drills using the database-restore runbook.
- Redis streams are a transient work queue; completed state is persisted in
  PostgreSQL. Do not treat Redis as the system of record.
- `RETENTION_DAYS` and any deletion of runs, sources or audit logs require
  explicit owner/administrator approval before enabling a cleanup job.

## Runbooks

- [Deployment](runbooks/deployment.md)
- [Worker down / queue backlog](runbooks/worker-down.md)
- [Database restore](runbooks/database-restore.md)
- [Secret rotation](runbooks/secret-rotation.md)
- [Rate limit tuning](runbooks/rate-limit-tuning.md)
