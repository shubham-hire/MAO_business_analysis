# Development Status

**Last updated:** Milestone 1 (Workspace Foundation)

This document tracks what is built, what is not, the decisions behind the current
implementation, and the next increments. It complements [`ARCHITECTURE.md`](./ARCHITECTURE.md),
which describes the long-term architecture.

## Completed: Milestone 1 — Workspace Foundation

The first milestone converts the run-only app into a conversational product-workspace
foundation while preserving the existing `/briefs` research workspace.

### Backend (`backend/app/workspace/`)

| Module | Responsibility |
| --- | --- |
| `schemas.py` | Validated, camelCase-alias Pydantic contracts: `Project`, `ProductProfile`, `PriceRange`, `Conversation`, `Message`, `ChatRequest`/`ChatResponse`, `IntentClassification`, `ConversationIntent`. |
| `repository.py` | Tenant-scoped persistence behind a `WorkspaceRepository` protocol: `MemoryWorkspaceRepository` (tests/offline dev) and `SqlWorkspaceRepository` (SQLAlchemy Core; SQLite in dev/tests, URL-compatible with PostgreSQL). Tables: `organizations`, `organization_members`, `projects`, `product_profiles`, `conversations`, `messages`. |
| `context.py` | Bounded context assembly: recent 8 messages / 4000-char window, deterministic rolling summary (max 1200 chars) built from older turns, and explicit `format_project_memory` used as the grounded system context. |
| `chat.py` | Intent classification (`classify_intent_rules` deterministic floor; optional LLM structured classification with rule fallback), honest capability notices for unavailable workflows, and grounded `generate_reply` through a `ChatCompletionProvider`. |
| `service.py` | `WorkspaceService` business logic: project CRUD, conversation CRUD, message send flow (classify → persist user message → generate reply → persist assistant message → auto-title → refresh rolling summary), tenant checks via `ProjectNotFound` / `ConversationNotFound`. |
| `routes.py` | Auth-protected REST endpoints mounted at `/projects` (all project and conversation routes are nested under a project). |

### HTTP API

All workspace routes require the existing bearer-token auth (`Authorization: Bearer <jwt>`)
and are scoped to the caller's organization/user; cross-tenant access returns `404`.

```text
GET    /projects
POST   /projects
GET    /projects/{project_id}
PATCH  /projects/{project_id}
GET    /projects/{project_id}/conversations
POST   /projects/{project_id}/conversations
GET    /projects/{project_id}/conversations/{conversation_id}
POST   /projects/{project_id}/conversations/{conversation_id}/messages
```

### LLM & chat providers

- `ChatCompletionProvider.generate_text` added to `providers/protocols.py`.
- `NvidiaLLMProvider.generate_text` implements plain-text replies with bounded
  retries, timeout handling, response validation, and `CHAT_MAX_TOKENS`
  (`CHAT_MAX_TOKENS`, default 900, max 4096). Existing structured generation is
  reused for intent classification with `max_attempts=1`.
- `build_llm_provider` is reused for both structured and chat calls. When
  `LLM_PROVIDER` is not `nvidia` or `NVIDIA_API_KEY` is missing, providers are
  `None` and the workspace falls back to explicitly labelled deterministic
  replies (`provider: "offline"`). Unavailable-agent intents return
  `provider: "system"` notices. No fake AI replies are produced.

### Frontend (`frontend/src/features/workspace/`)

- Routes: `/workspace` (project list / first project) and `/workspace/:projectId`.
- Three-pane workspace:
  - **Sidebar**: project list, New project, Updated/active state, link to Briefs, account footer.
  - **Main**: product profile overview with inline editing (`ProductProfileForm`,
    client-side validation mirroring backend rules), evidence-first research
    handoff card to Briefs, milestone status card.
  - **Assistant**: conversation switcher, lazy conversation creation on first
    send, persisted messages with provider badges, scroll anchoring, sending and
    error states, Enter-to-send / Shift+Enter newline, draft preserved on failure.
- Routing/auth: landing primary CTA opens `/workspace`; workspace routes are
  auth-guarded when `authEnabled`; post-login redirect honours deep links.
  Existing `/briefs` workspace keeps working and gains a "Product workspace" top-nav link.
- API adapter (`api.ts`): `httpWorkspaceApi` when `VITE_API_BASE_URL` is set;
  otherwise an in-memory fixture adapter that labels messages as preview data.

### Tests

**Standing policy (applies to every milestone):** after each milestone, run a
thorough unit and integration test pass — not just smoke tests. Cover schema
contracts and edge cases, provider failures/fallbacks, repository tenant
isolation and ordering, service flows, real FastAPI HTTP routes against SQLite
(including restart persistence), and frontend adapter/form/component journeys.
Run `make test`, `make typecheck`, `make lint` and `make build` before
committing. Bugs found during this pass must be fixed with a regression test
that fails without the fix.

Milestone 1 coverage:

- Backend unit tests (`backend/tests/test_workspace.py`): product-profile
  trimming contract (required text fields stay `""`, optional fields become
  `None`), out-of-contract payload rejections (price range, currency, 21
  competitors, unknown fields, length limits, confidence bounds), context
  selection/truncation/summary pairing, rule + LLM intent classification and
  fallbacks, unsupported-intent system notices without chat-provider calls,
  offline/empty/error reply grounding, auto-title once + 60-char truncation,
  partial project updates, 6-turn bounded memory window, and in-memory/SQLite
  repository membership guards and ordering. New `generate_text` provider tests
  live in `backend/tests/test_nvidia_provider.py`.
- Backend HTTP integration tests (`backend/tests/test_workspace_api.py`): real
  FastAPI app + SQLite covering 401 auth on every route, 422 validation matrix
  with no partial persistence, minimal projects with blank profile fields
  surviving restart, conversation title trimming and newest-first ordering,
  404 error-body contract for unknown/cross-project/cross-tenant IDs, and an
  injected-provider chat flow verifying bounded context passed to the model and
  restart persistence of messages/providers.
- Frontend unit tests (`profileForm.test.ts`, `api.test.ts`,
  `WorkspacePage.test.tsx`, `App.test.tsx`): form parsing/validation incl. the
  20-competitor cap and zero prices, fixture adapter CRUD/cloning/errors and
  preview labelling, fetch-mocked `httpWorkspaceApi` paths, methods, bodies,
  bearer header and error handling, UI send/Enter/Shift+Enter, conversation
  switching/lazy creation, failure recovery, deep links, briefs handoff and
  workspace sign-out.
- Frontend integration test (`integration.test.tsx`): full journey on one
  shared fixture adapter — create project, edit profile, send a message
  (preview reply), create a second conversation and switch back.

`make test` (179 backend, 59 frontend), `make typecheck`, `make lint` and
`make build` pass.

## Decisions

- **SQLAlchemy Core, no new dependencies**: the workspace store creates its
  tables from metadata with `create_all`; migrations (Alembic) are deferred
  until schema evolution needs them. `DATABASE_URL=memory` keeps the in-process
  repository for tests/offline dev, matching the existing auth/run stores.
- **Separate `ChatCompletionProvider` protocol** rather than widening the
  structured-only `LLMProvider` contract; `NvidiaLLMProvider` satisfies both.
- **Intent routing**: deterministic keyword rules are the floor; an optional
  LLM classifier result overrides only when validated. `INFORMATION_QUERY` and
  `GENERAL_CONVERSATION` get model replies grounded in saved project memory;
  all other intents return explicit "not available yet" system notices.
- **Memory**: project profile plus rolling summary and bounded recent window
  are sent as context; full history is never sent. Research memory explicitly
  reports that no research runs are linked yet.
- **No new frontend UI libraries**: the workspace follows the existing plain CSS
  dark-theme design tokens in `briefs.css` using a dedicated `workspace.css`.
- **Existing `/briefs` flow preserved**; `/runs` continues to canonicalize to
  `/briefs`.
- **Profile validation parity**: required profile text fields trim to `""`
  (staying non-optional for response/SQLite contracts) while optional fields
  trim to `None`; competitors dedupe case-insensitively and are capped at 20 in
  both the backend schema and the frontend form.

## Not yet implemented (Milestone 2+)

- Multi-agent orchestrator and agent registry/builder (temporary and persistent
  agents, versions, permissions, sandboxed custom tools).
- Structured research plans, parallel task execution, retries/timeouts/cancel,
  SSE progress, evidence-linked research memories linked to projects.
- Dynamic validated dashboard schema, reusable React renderers, conversational
  partial edits, versioning and rollback.
- Wiring `NEW_RESEARCH_REQUEST`, `DASHBOARD_MODIFICATION`, `AGENT_*` intents to
  real executions (currently honest capability notices).
- Alembic migrations and PostgreSQL/pgvector verification.
- Rate limiting, audit log persistence, and additional RBAC roles beyond the
  existing single-owner organization model.

## Known limitations

- The in-memory repositories do not survive restart; use a SQLAlchemy
  `DATABASE_URL` for persistence.
- Live LLM replies require `LLM_PROVIDER=nvidia` and `NVIDIA_API_KEY`.
- Research briefs are not yet linked to workspace projects/conversations.
- The fixture frontend adapter is preview-only and clearly labelled.

## Next steps

1. **Milestone 2**: research orchestration — project-linked research requests,
   plan validation, agent registry and temporary task agents, SSE progress,
   evidence/claims persistence and research memory retrieval into chat context.
2. **Milestone 3**: dynamic dashboard schema and renderers with conversational
   edits/versioning; agent builder UI and APIs.
3. **Hardening**: Alembic migrations, rate limiting, audit logs, richer
   permission model, prompt-injection defenses on retrieved sources.

## Commands

```bash
make test        # frontend vitest + backend pytest
make typecheck   # tsc --noEmit
make lint        # eslint
make build       # vite production build
```
