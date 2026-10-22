# CLAUDE.md — AI Analytics Platform (FYP)

Final Year Project: a web platform where a user signs in, uploads a business dataset, picks its niche,
selects analysis features from a checklist, and gets cleaned data, quality report, KPIs, dashboards,
predictions, a what-if simulator, and a decision-support chatbot — all grounded in computed results.

## Status

Done: Phase 1 (auth, upload, profiling, app shell), Phase 1b (multi-niche, ~100 roles, column usage),
Phase 2 (feature checklist, run queue/executor, cleaning, data quality, results UI), Supply Chain niche, and
Phase 3 (safe KPI formula language, 6–10 KPIs per niche, time axis with partial-period handling, chart engine,
5 descriptive analytics stages, KPIs + Analytics tabs, KPI cards with colour-by-meaning, varied breakdown charts,
computed insight lines), and Phase 4 (prediction with leakage guard, forecasting with bands, what-if simulator with
scenarios, Predictions + What-if tabs). Phases 3 and 4 live on branches `phase3-kpis-analytics` /
`phase4-predict-whatif`; Phase 4 is complete, pending user approval of the merge.
**Next: Phase 5** — decision-support chatbot (pluggable LLMProvider, read-only result tools, AI role suggestions);
needs a plan (superpowers:writing-plans), then subagent-driven execution (keep usage lean: sonnet implementers/
reviewers, haiku for small re-reviews, opus only for the final whole-branch review; pair small tasks).
Spec: `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md` (source of truth, incl. §12 amendment).
Manual test data: `test-data/supply_chain_orders.csv` (messy supply-chain orders; use niches Supply Chain + Sales/Retail).

## Fixed decisions (do not change without asking the user)

| Area | Decision |
|---|---|
| Frontend | React + TypeScript (Vite), Tailwind CSS, Recharts, React Router |
| Backend | Python FastAPI, pandas, scikit-learn |
| Database | PostgreSQL (results stored as JSONB) |
| Run mode | Local via Docker Compose (frontend, backend, postgres) |
| LLM | Pluggable `LLMProvider` interface; adapters: Claude, OpenAI, Gemini, Ollama — chosen via `LLM_PROVIDER` env; never hard-code a vendor |
| Uploads | CSV + Excel (.xlsx/.xls), max ~50 MB, processed in-memory with pandas |
| Niches | Built-in templates (Sales/Retail, Delivery Logistics, Supply Chain/Inventory, HR/Employee, Finance, Marketing, Healthcare Ops) + "Other"; a dataset picks 1–3 niches (first = primary); "Other" only on its own |
| Jobs | Background worker thread pool + `analysis_runs` status table (`queued → running → done/failed`); frontend polls. No Celery/Redis. |

## Core principles

1. **No hallucinated numbers.** Every KPI/metric/prediction is computed by deterministic code.
   The LLM only explains and recommends using tool calls that read stored computed results, and
   must cite them. If a value isn't computed, the answer is "not available", never an estimate.
2. **KPIs require evidence.** Each KPI in a niche template declares its formula and required
   column roles. Compute it only when those roles are confidently mapped; otherwise report
   "not available — missing <role>".
3. **Capability-aware checklist.** Features the dataset can't support are disabled with a reason
   (e.g. "Forecasting needs a date column").
4. **Privacy first.** The LLM never receives raw rows — only aggregates/results. Users can only
   access their own data (enforce ownership in every query). Uploaded files are encrypted at rest.
5. **Small, focused units.** One module per responsibility (auth, datasets, pipeline stages,
   simulate, chat, runs). Keep files small; split when they grow.

## Established rules (decided with the user — keep consistent)

- **Roles:** token-aware name matching (exact 0.9, column named as role id 0.95, forward containment 0.7,
  reverse 0.45; threshold 0.6; +0.1/−0.3 plausibility incl. lat/long ranges). Generic words (amount, rate, count,
  score, status, sales…) match only whole names via per-template `exact_only`. One column per role except multi
  roles `cost, latitude, longitude, city`. Overrides: `null` = explicit "no role"; type must match.
  Every column has `usage`: kpi_role | measure | dimension | flag | time | excluded.
- **Cleaning:** never renames columns or touches excluded (id/text) columns; missing <5% median/mode, 5–40% impute +
  `<col>_was_missing`, >40% drop; dates never imputed; tie spellings left as-is; outliers flagged (IQR 1.5×, bounds
  from observed values only; skip ids, lat/long, ≤10 distinct values, rating roles), never removed; cleaned file
  stored per run.
- **Quality:** dimensions with nothing to measure are omitted (never a default 100); cleaning failed → after/delta
  null; UI shows "Not enough data" instead of numbers.
- **KPIs:** formulas parsed by an AST whitelist (no eval); missing role → unavailable with reason; multi role with >1
  holder → "unavailable: ambiguous"; aggregates over no data → unavailable (never 0; a pure count may be 0); no KPI
  targets invented; units `none` when the role doesn't fix the unit. Time axis = `date` role else first of ship/
  pickup/delivery/admission/discharge date (not hire/due date); dates outside 1900..today+1 ignored and counted;
  week ≤90d, month ≤3y, else quarter; deltas compare the last two complete periods (named, e.g. "Sep vs Aug");
  percent deltas in points; partial last point dashed. Imputed values disclosed per KPI ("up to N").
- **Analytics/charts:** sum only ADDITIVE_ROLES (revenue, cost, profit, quantity, weight, distance, …), else mean;
  privacy floor: dimensions >200 distinct or >50% unique skipped, groups <5 rows folded/omitted; payloads are
  aggregates only (scatter ≤500 sampled points flagged `contains_points`, to be stripped from LLM tools).
- **AI role suggestions** deferred to Phase 5 (LLM proposes from names+types only, user confirms).
- **UI:** Overview = score card (before→after, dimension bars) + icon tiles + "What cleaning did" + "Top issues";
  Data Quality chart = dumbbell before→after on a zoomed axis. KPI cards: hero row of 3, colour by meaning
  (improving green / worsening red), category accent palette (cat-* tokens), area trend with min/max markers;
  breakdowns: donut (additive ≤6 groups), lollipop (averages/rates), gradient ranked bars (additive >6); every chart
  card has a deterministic one-line insight. User reviews visual changes via screenshots.
- **Predictive (Phase 4):** metrics are held-out only (5-fold CV mean ± std) and always shown next to a simple-guess
  baseline; `weak_model` (best − baseline < 0.05) and `suspiciously_good` flags drive danger/warning banners.
  Leakage guard: target, id/text/cleaning-added columns and raw dates are excluded; role-based derivation rules
  (e.g. revenue ← price×quantity, late flag ← delivery/promised time); |r| ≥ 0.98 and single-feature CV ≥ 0.98 are
  dropped, each listed with a reason. Never train on imputed targets (rows with a missing target before cleaning are
  dropped). Classification needs 2–20 classes, ≥10 rows each. Forecast needs ≥12 complete periods, shows 80%/95%
  bands and a holdout error, never fits the partial last period, else "unavailable" with a reason. What-if is
  bounded to the observed range (400 `out_of_range`; UI sliders clamp), flags values outside p5–p95, shows ≤6 drivers,
  falls back to formula mode (KPI inputs scaled by %) when no model exists; outputs labelled estimates.
- **Model set & fit diagnostics (benchmarked, see `.superpowers/model-benchmark.md`):** candidates = simple guess,
  linear (Ridge/Logistic), bounded random forest, *regularised* HistGradientBoosting (early stopping, 15 leaves,
  min leaf 20, L2 1.0, lr 0.06). No XGBoost/LightGBM/ExtraTrees (no measured gain). Minority class < 30% → class
  weights (weighted boosting on ≤10k stratified rows, 1 thread). Skewed non-negative regression targets (skew > 1)
  → log1p for RF/boosting only, and MAE drives best-model choice, weak flag (<10% better than guess), unstable
  (MAE std/mean > 0.30) and fit gap; otherwise R²/macro-F1. Every model shows training vs held-out score and a fit
  badge (good / overfitting gap > 0.10 (MAE rel. 0.30) / severe > 0.25 (0.50) / no signal / unstable). Learning
  curve (shuffled, 3-fold) on the best model when ≤20k rows; failures skip it, never fail the run.

## Backend layout (planned)

```
backend/app/
  auth/       register, login, refresh, logout (argon2, JWT, rate limiting)
  datasets/   upload, validation (extension + magic bytes + size), encrypted storage
  pipeline/   profile → clean → quality → kpis → analytics → models
  niches/     KPI template definitions per niche
  simulate/   what-if re-scoring of trained models
  chat/       LLM provider interface + read-only result tools
  runs/       job status + history (feeds sidebar log)
```

## Security conventions

- Passwords hashed with argon2; never log secrets, tokens, or dataset contents.
- JWT access token held in memory on the client; refresh token in httpOnly, SameSite cookie.
- Every data endpoint checks `owner_id == current_user.id`.
- Validate uploads by extension, magic bytes, and size; sanitize filenames; store under
  per-user directories with generated names.
- Secrets come from `.env` (never committed); provide `.env.example`.
- Write security-relevant events (login, failed login, upload, delete) to `audit_log`.

## UI theme — "Frosted aura"

| Token | Hex | Use |
|---|---|---|
| primary | `#5C7E8F` | slate-blue: primary actions, active nav, chart primary |
| muted | `#A2A2A2` | secondary text, borders, disabled states |
| frost | `#D4DDE2` | surfaces, sidebar, cards background tint |
| white | `#FFFFFF` | page/card background |

Define these as Tailwind theme tokens; don't scatter raw hex values in components. Derived
tints/shades of these are fine; semantic success/warning/danger tones only for visual cues
(desaturated to match the palette).

**Charts & visual cues:** the backend `charts/` engine picks a suitable chart type from data shape
(see spec §8.2). KPI cards show delta arrows, sparklines, target status; quality gauge; confidence
badges; forecast bands; outlier highlights; skeleton loaders and empty states.

**UI references (patterns, not branding):** Linear/Vercel sidebar & typography, Stripe Dashboard
KPI cards & tables, Mixpanel/Amplitude chart grids, Notion/ChatGPT chat drawer. Inter font, 8-px
grid, rounded-xl cards, subtle borders, frosted-glass blur only on sidebar and top bar. Clean,
professional look; collapsible left sidebar containing main features and the recent
analysis-run log.

## User flow

Login → upload dataset + choose niche → feature checklist (capability-aware) → run →
results dashboard (quality, KPIs, analytics, predictions, what-if) → chatbot for decisions.
Sidebar log lists recent runs; clicking reopens results.

## Workflow

- Follow the superpowers process: approved spec → implementation plan → build in phases.
- Build order: (1) auth + upload, (2) cleaning + quality, (3) KPIs + dashboards,
  (4) predictive + what-if, (5) chatbot.
- Test-driven for backend logic (pytest); each phase ends with a working, demoable app.
- Keep this file updated when decisions or commands change.

## Commands

```bash
cp .env.example .env   # then generate keys:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # FILE_ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"                               # JWT_SECRET
docker compose up -d --build                          # app :5173, API :8000
docker compose run --rm backend pytest                # backend tests
docker compose run --rm frontend npx vitest run       # frontend tests
cd e2e && npx playwright test                         # E2E (stack running; PW_CHANNEL=chrome to use installed Chrome)
```
