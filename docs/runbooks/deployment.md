# Deployment runbook (local stack)

1. Copy `backend/.env.example` to `backend/.env` and set a long random
   `AUTH_SECRET` (>=32 chars). Set `ADMIN_EMAILS` if an admin should be
   bootstrapped on registration, and `REQUIRE_APPROVAL=true` if new accounts
   must be approved before use.
2. Start services: `docker compose up --build -d`.
3. `backend` runs `alembic upgrade head` before uvicorn starts. On an existing
   database created before M4, back it up first, then run
   `alembic stamp 0001_baseline && alembic upgrade head`.
4. Verify `GET /healthz` returns `{"status":"ok"}` and `GET /readyz` returns
   `{"status":"ok"}` with `database: ok` and `redis: ok`.
5. Verify `docker compose ps` shows `worker` running; check `/metrics`
   `queue_depth` and `worker_heartbeat_age_seconds`, plus `/admin/health`
   `workerMode`.
6. Run one offline research run end-to-end (create project, confirm market,
   watch SSE to `event: done`, download report) before allowing users in.

All external providers stay offline unless `SOURCE_PROVIDER=tavily` /
`LLM_PROVIDER=nvidia` and their server-side keys are configured.
