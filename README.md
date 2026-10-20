# AI Analytics Platform (FYP)

Sign in, upload a business dataset, pick its niche, and get computed, grounded analytics.
Design spec (source of truth): `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md`.

## Prerequisites

- Docker Desktop (Compose v2)
- Node 20 (only for the Playwright E2E test)

## Setup

```bash
cp .env.example .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # -> FILE_ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"                               # -> JWT_SECRET
```

Paste the two generated values into `.env` and set a real `POSTGRES_PASSWORD`
(keep it consistent with `DATABASE_URL` / `TEST_DATABASE_URL`).

## Run

```bash
docker compose up -d --build
```

- App: http://localhost:5173
- API: http://localhost:8000 (health: `/api/health`, docs: `/docs`)

Sample datasets for every niche are in `samples/`.

## Tests

```bash
docker compose run --rm backend pytest                 # backend
docker compose run --rm frontend npx vitest run        # frontend
cd e2e && npm install && npx playwright install chromium && npx playwright test   # E2E (stack must be running)
```

If the bundled Chromium cannot launch, run the E2E with an installed Chrome: `PW_CHANNEL=chrome npx playwright test`.

## Architecture

React + TypeScript (Vite, Tailwind) frontend, FastAPI + pandas backend, PostgreSQL (JSONB results),
all via Docker Compose. Vite proxies `/api` to the backend. See the spec and `CLAUDE.md` for details.

## Phase 1 features

- Register / login / logout (argon2, JWT access token in memory, httpOnly refresh cookie)
- CSV/Excel upload with validation (extension, magic bytes, size) and encrypted storage
- Column profiling with role detection, capability flags, and manual role review
- Dataset list and delete, settings/privacy page
- Collapsible sidebar app shell
