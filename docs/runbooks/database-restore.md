# Database backup and restore

**Backup (PostgreSQL):**
```bash
docker compose exec -T postgres pg_dump -Fc -U tracer tracer > tracer-$(date +%F).dump
```
Store backups outside the container volume and verify a restore drill regularly.

**Restore to a fresh database:**
```bash
docker compose stop backend worker
docker compose exec -T postgres dropdb -U tracer --if-exists tracer
docker compose exec -T postgres createdb -U tracer tracer
docker compose exec -T postgres pg_restore -U tracer -d tracer < tracer-YYYY-MM-DD.dump
docker compose start backend worker
```
`backend` runs `alembic upgrade head` on start; Alembic revisions are additive
and will not drop existing rows.

**Retention:** do not delete runs, sources, audit logs or snapshots without
explicit owner/administrator approval. Redis streams expire after 24 hours and
are never the system of record.
