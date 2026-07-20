# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

MeetingMind AI — an AI meeting-management SaaS. Users upload meeting audio/video into multi-tenant workspaces; the platform transcribes (Whisper or AWS Transcribe), summarizes and extracts action items/topics (Ollama/Claude/OpenAI/Bedrock), and bills via Stripe subscription tiers.

**`PROJECT_OVERVIEW.md` is the single source of truth for project status.** Read its "📍 RESUME HERE" section first each session. Whenever you make a meaningful change, update its top `Last Updated` timestamp and add a row to its Version History table.

## Current status (as of 2026-07-06)

- **Sprints 1–4 complete:** auth (JWT + refresh cookies), workspaces/members with role-based rules, upload→transcribe→summarize pipeline, Stripe billing (Checkout/Portal/webhooks, INR-aware, 402 limit enforcement), slowapi rate limiting, 90-test pytest suite, lean production Dockerfile.
- **Deployment in progress:** frontend is live on Vercel (`https://meeting-ai-ten.vercel.app`). Backend is being test-deployed to Render (see `RENDER_DEPLOYMENT_GUIDE.md`, 2026-06-30) before the final AWS EC2 + ECR deploy (see `AWS_DEPLOYMENT_GUIDE.md`). Production env targets: `TRANSCRIPTION_SERVICE=aws_transcribe`, `LLM_PROVIDER=bedrock`.
- **`infrastructure/observability/`** — Terraform for CloudWatch alarms/dashboard/log groups/budget + SNS (newer than PROJECT_OVERVIEW; not yet documented there).
- The GitHub Actions workflow described in PROJECT_OVERVIEW (`.github/workflows/meetingmind-ci-cd.yml`) is **not inside this repo** — there is no `.github/` here. Render auto-deploys on push to `main` instead.
- Sprint 5 planned: exports, integrations, multi-language, Secrets Manager activation (`backend/app/core/config_secrets_manager.py` is ready but not active).

## Commands

All backend commands run from `backend/`, frontend commands from `frontend/`.

```powershell
# Database (Postgres 16 in Docker, host port 5433)
docker compose up -d db

# Backend dev server (host Python venv, hot reload) — http://localhost:8000, Swagger at /docs (dev only)
cd backend; .\venv\Scripts\python.exe -m uvicorn app.main:app --reload

# Migrations (real migrations live in app/infrastructure/migrations/ — see gotchas)
cd backend; alembic upgrade head

# Tests (90 tests; slow ~9 min because local Whisper runs)
cd backend; python -m pytest tests/ -q --tb=short
# Single file / single test
python -m pytest tests/test_auth.py -q
python -m pytest tests/test_auth.py::test_register_success -q

# Lint (matches CI)
cd backend; ruff check app/ --select E,W,F --ignore E501

# Frontend dev server — http://localhost:3000
cd frontend; npm run dev

# Frontend lint + typecheck
cd frontend; npm run lint
cd frontend; .\node_modules\.bin\tsc.cmd --noEmit

# Production Docker image (lean, no Whisper/PyTorch, ~800MB)
docker build -t meetingmind-backend ./backend
```

Dependency split: `backend/requirements.txt` is production/CI (no openai-whisper); `backend/requirements-dev.txt` adds local Whisper. Local dev also expects `ollama serve` with `llama3.1` pulled for free summarization.

## Architecture

### Backend (FastAPI, layered)

`app/api/v1/endpoints/` (auth, workspaces, meetings, billing, employees) → `app/services/` → `app/infrastructure/repositories/` → `app/domain/models.py` (SQLAlchemy ORM). Config is pydantic-settings in `app/core/config.py` reading `.env`.

**Everything pluggable is behind an env-switched factory — never hardcode a provider:**

| Concern | Factory | Env var | Options |
|---|---|---|---|
| Transcription | `services/transcription_factory.py` | `TRANSCRIPTION_SERVICE` | `whisper` (dev default) / `aws_transcribe` (prod, speaker labels) |
| LLM | `services/llm_provider.py` (`LLMFactory`) | `LLM_PROVIDER` | `ollama` (dev) / `claude` / `openai` / `bedrock` (prod) |
| Storage | `services/s3_factory.py` | `USE_LOCAL_STORAGE` | `LocalStorageService` (disk, dev) / `S3Service` |
| Email | `services/email_factory.py` | `EMAIL_SERVICE` | `smtp` (Gmail app password, dev default) / `ses` (prod, reuses AWS creds). Unconfigured → endpoints 503 (like Stripe) |

**Job queue is PostgreSQL, not Redis** (ADR-1): `services/db_job_queue.py` polls the `async_jobs` table every 5s from an in-process worker started by the FastAPI lifespan hook in `app/main.py`. `services/db_workers.py` holds `process_meeting_file` (transcribe → summarize → status `completed`/`failed`). Workers open their own DB session — never pass a `Session` as a job argument (not JSON-serializable). `services/job_queue.py` and `services/workers.py` are the abandoned ARQ/Redis versions — ignore them.

**Multi-tenancy:** meeting and billing endpoints require an `X-Workspace-ID` header; membership is validated per request. Roles: member (view) < admin (manage members, edit workspace) < owner (delete, grant owner). The last owner can't be demoted/removed.

**Billing:** `domain/plans.py` defines Free/Pro/Business/Enterprise limits and currency-aware prices (USD/INR — Stripe account is India-based, so INR). `subscription_service.assert_can_upload` enforces monthly meeting count + storage quotas on upload with HTTP 402. Stripe webhook syncs the `subscriptions` table. Stripe SDK objects don't support `.get()` — use the `_f()` accessor pattern in `stripe_service.py`. Billing endpoints return 503 gracefully when `STRIPE_SECRET_KEY` is empty (tests rely on this).

**Rate limiting:** `app/core/limiter.py` — slowapi, but `_TestingLimiter` no-ops all limits when `TESTING=true` is set **before any `app.*` import**. That's why `backend/conftest.py` is exactly two lines setting the env var; do not add imports above it.

### Frontend (Next.js App Router)

⚠️ **Next.js 16.2.9 / React 19 — newer than training data.** Per `frontend/AGENTS.md`: read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing Next.js code.

- Route groups: `app/(auth)/` (login, register) and `app/(dashboard)/` (dashboard, meetings, upload, billing, workspace, settings) with an auth-guarded dashboard layout.
- `lib/api.ts` — single axios instance: `NEXT_PUBLIC_API_URL` base, Bearer token from localStorage, HttpOnly refresh-token cookie, 401→refresh→retry queue, plus all typed API helpers (`authApi`, `meetingApi`, `billingApi`, …). Add new endpoints here.
- State: Zustand (`store/auth.ts`, `store/ui.ts`); server data via React Query v5; forms via react-hook-form + Zod; Tailwind v4 with **emerald** accent.
- Backend user names are `first_name`/`last_name` (not `full_name`) — use the `displayName`/`splitName` helpers.
- After upload, the UI polls `GET /meetings/{id}/job-status` every 5–10s until `completed`/`failed`.

### Database

Migration chain (Alembic): `902ea1b4c3a1` (initial) → `b2f1c3d4e5a6` (meeting processing fields) → `c3a2b1d4e5f6` (subscriptions) → `d4e5f6a7b8c9` (cost tracking/cache) → `e5f6a7b8c9d0` (employees + action_assignments). Tables: users, workspaces, workspace_members, meetings (soft-delete via `deleted_at`), subscriptions (one per workspace), async_jobs, api_costs, transcript_cache, employees (workspace directory, hard delete), action_assignments (assignment-email send records with employee snapshots).

## Gotchas

- **Two migration directories exist.** The live one is `backend/app/infrastructure/migrations/versions/` (per `alembic.ini` `script_location`). `backend/alembic/versions/` (revisions 001–004) is stale/orphaned — don't add migrations there.
- Postgres is on host port **5433**, not 5432 (`docker-compose.yml`).
- `async_jobs.id` is `String(255)` — descriptive ids like `process_meeting_<uuid>` previously overflowed a 36-char column and silently killed the pipeline.
- Transcription must leave meeting status at `processing`; only summarization sets `completed`/`failed`.
- LLM summary output goes through `_parse_llm_summary()` in `db_workers.py` (tolerates code fences, preambles, alternate keys) — route new LLM output parsing through it.
- Rate limits will 429 during manual API testing (login 10/min, register 5/min, upload 20/min); set `TESTING=true` to bypass.
- **Live secrets on disk (gitignored/untracked but present):** `backend/.env`, `backend/meetingmind-prod.env`, `backend/.env-updatedat2110`, `meetingmind-deploy_accessKeys.csv`, `stripinfo.txt`, and real keys pasted inside `RENDER_DEPLOYMENT_GUIDE.md`. Never commit or echo these.
- E2E/dev scripts in `backend/`: `e2e_pipeline_test.py` (full upload→summarize round trip), `e2e_stripe_test.py`, `smoke_sprint3.py`, `verify_pipeline.py`; `sample_meeting.wav` is the test audio.
