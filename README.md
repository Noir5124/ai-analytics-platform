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

## Features

- **Accounts & security:** register / login / logout (argon2, in-memory JWT, rotating httpOnly refresh cookie,
  lockout, rate limits, audit log); per-user data isolation; encrypted file storage; delete data / account.
- **Upload & profiling:** CSV/Excel with validation (extension, magic bytes, size, decompression limits);
  1–3 niches per dataset (Sales/Retail, Delivery Logistics, Supply Chain/Inventory, HR, Finance, Marketing,
  Healthcare Ops, Other); ~100 business roles with confidence; every column gets a usage
  (KPI role / measure / dimension / flag / time / excluded); manual role review.
- **Analysis runs:** capability-aware feature checklist; background run queue with live progress; recent runs in
  the sidebar.
- **Cleaning & data quality:** logged cleaning actions (types, spellings, duplicates, missing values, outlier flags);
  quality scored before/after on completeness, uniqueness, validity, consistency, timeliness.
- **KPIs:** 6–10 evidence-backed KPIs per niche from a safe formula language; period-over-period change on complete
  periods; "not available" with a reason instead of guesses; formula, columns and row counts shown per KPI.
- **Analytics & dashboards:** distributions, correlations, segments, trends, top/bottom — chart type chosen from
  the data shape; computed one-line insights; PNG/CSV export.
- **Prediction & forecast:** pick a column to predict; four models compared by cross-validation against a simple
  guess, with leakage guard, "weak model" and "too good to be true" warnings, drivers, and predicted-vs-actual or
  confusion matrix. Forecast a metric 1–12 periods ahead with 80%/95% bands and holdout error.
- **What-if simulator:** move inputs within the range seen in your data and see the model's estimate (or KPIs, if
  no model); save and compare up to 4 scenarios. Always labelled as estimates, not guarantees.

Manual test data: `test-data/supply_chain_orders.csv` (use niches Supply Chain / Inventory + Sales / Retail).
