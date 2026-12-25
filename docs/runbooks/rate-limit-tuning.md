# Rate limit tuning

Buckets and current env defaults (see `backend/.env.example`):

| Bucket | Env | Default | Window |
|---|---|---|---|
| General API | `RATE_LIMIT_API_PER_MINUTE` | 600 | 60s |
| Chat | `RATE_LIMIT_CHAT_PER_MINUTE` | 120 | 60s |
| Dashboard edits | `RATE_LIMIT_DASHBOARD_EDITS_PER_MINUTE` | 60 | 60s |
| Research runs | `RATE_LIMIT_RUNS_PER_HOUR` | 30 | 3600s |
| Agent executions | `RATE_LIMIT_AGENT_EXECUTIONS_PER_HOUR` | 40 | 3600s |
| Auth/IP | `RATE_LIMIT_LOGIN_PER_MINUTE` | 30 | 60s |

1. Inspect `rate_limit_rejections_total{bucket}` in `/metrics` and
   `security.rate_limited` audit events before changing limits.
2. Costs per run are `cost_basis: "not_measured"` until
   `COST_ESTIMATE_ENABLED=true` and real unit prices are configured; do not
   tighten limits based on invented costs.
3. Tune one bucket at a time via environment variables and restart `backend`.
   Redis Lua windows are shared across replicas; in-memory windows are per-process.
4. Health endpoints `/healthz` and `/readyz` are exempt. `Retry-After` and
   `X-RateLimit-*` headers tell clients when to retry.
