# Worker down / queue backlog

**Symptoms:** `/readyz` reports `redis: unavailable`, `queue_depth` grows, runs
stay `queued` or `running` with no events.

1. Check `docker compose ps worker redis postgres` and logs:
   `docker compose logs --tail=100 worker`.
2. Confirm Redis is reachable: `docker compose exec redis redis-cli ping`.
3. Restart the worker: `docker compose restart worker`. On startup,
   `WorkerLoop.recover()` calls `XREADGROUP`/stale-lease recovery for jobs whose
   `lease_expires_at` passed, and their runs continue from the persisted
   snapshot. Idempotency keys prevent duplicate finalization.
4. If runs are stuck in `running` with no active lease, verify audit events
   `worker.stale_leases_recovered` and `run.finished`; do not manually rewrite
   run snapshots.
5. If failures repeat, inspect `dlq:research` / `dlq:agent_exec` streams and
   `worker.job_failed` audit details for `error_code`; fix the cause before
   replaying jobs.
6. After recovery, confirm `/metrics` `queue_depth` returns to zero and SSE
   closes with `event: done`.
