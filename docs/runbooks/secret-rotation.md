# Secret rotation

1. Generate a new secret: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. Set `AUTH_PREVIOUS_SECRETS` to the old `AUTH_SECRET` and set `AUTH_SECRET` to
   the new value in `backend/.env` (or Docker environment).
3. Restart `backend` and `worker` (`docker compose restart backend worker`).
   Tokens signed with the previous secret remain valid during the grace window.
4. Notify users to sign in again; after the old tokens expire
   (`AUTH_TOKEN_HOURS`, default 24h), remove the old secret from
   `AUTH_PREVIOUS_SECRETS` and restart again.
5. Verify `auth.login` emits `auth.login` audit events and `/admin/health`
   reports `ok`. Never commit `.env`, tokens or provider keys; audit and JSON
   log redaction scrubs secret-like fields.
