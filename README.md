# Horizon: AI Analytics Platform (FYP)

Sign in, upload a business dataset, pick its niche, and get computed, grounded analytics.
Design spec (source of truth): `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md`.
**How it works** (pipeline, user flow, and why each ML/DL model was chosen): [`docs/how-horizon-works.md`](docs/how-horizon-works.md).
**Technical reference** (every parameter, threshold, endpoint and evaluation result, for the report and viva): [`docs/horizon-technical-reference.md`](docs/horizon-technical-reference.md).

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

### Optional: GPU profile (TabICL deep-learning model)

On a machine with an NVIDIA GPU (Docker Desktop + WSL2 or the NVIDIA container toolkit; the host driver is enough, CUDA
ships inside the image), the model comparison can include TabICL, a pretrained tabular foundation model. It is
used for up to 20,000 rows and 500 inputs; on CPU-only setups the app simply lists it as "GPU not available".
Run the GPU backend **instead of** the normal one (both use port 8000):

```bash
docker compose stop backend
docker compose --profile gpu up -d --build --no-deps backend-gpu   # first build downloads ~6 GB (PyTorch + weights)
docker compose stop backend-gpu && docker compose up -d backend    # back to the CPU backend
```

The GPU image is not yet verified on the project's GTX 1650 (planned after Phase 5). `backend-gpu` takes over the `backend` network name, so the frontend and database need no changes. Model weights are
downloaded once while building the image; running it never touches the network.

## AI assistant (optional)

The decision-support assistant answers questions about a finished run and can suggest column roles. It is off by default.
Choose a provider in `.env` (`gemini`, `claude`, `openai` or `ollama`) and add its key, for example:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=<your key>
```

then restart the backend with `docker compose up -d backend`. Other settings are listed in `.env.example`.

- Answers come from tools that read your stored results; the model never receives raw rows, only aggregates.
- Numbers in replies are checked against those results; any that cannot be found are marked "Unverified".
- Role suggestions use column names and types only. Nothing is applied until you accept a suggestion and save.
- Limit: 20 assistant requests per minute per user.

Without a provider the app works as before and the assistant drawer explains how to set one up.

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
- **Prediction & forecast:** pick a column to predict; the best of several models (linear, forest, gradient boosting,
  CatBoost, and TabICL on the GPU profile) is chosen by validation that fits your data (later periods for dated data,
  unseen entities for repeated ids, else shuffled folds) and always compared with a simple guess. Leakage guard,
  plain-language reliability, driver sentences, and 90% ranges. Forecast a metric 1-12 periods ahead with an
  automatically chosen model, 80%/95% bands and holdout error.
- **What-if simulator:** quick presets, a goal finder that suggests up to 3 small input changes, fine-tune sliders within
  the range seen in your data, and saved scenarios (up to 4). Always labelled as estimates and associations, not
  guarantees.

Manual test data: `test-data/supply_chain_orders.csv` (use niches Supply Chain / Inventory + Sales / Retail).

Third-party licences: [docs/third-party-licences.md](docs/third-party-licences.md).
