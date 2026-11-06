# CLAUDE.md — Horizon (AI Analytics Platform, FYP)

Final Year Project: a web platform where a user signs in, uploads a business dataset, picks its niche,
selects analysis features from a checklist, and gets cleaned data, quality report, KPIs, dashboards,
predictions, a what-if simulator, and a decision-support chatbot — all grounded in computed results.

## Status

Done: Phase 1 (auth, upload, profiling, app shell), Phase 1b (multi-niche, ~100 roles, column usage),
Phase 2 (feature checklist, run queue/executor, cleaning, data quality, results UI), Supply Chain niche,
Phase 3 (safe KPI formula language, 6-10 KPIs per niche, time axis, chart engine, descriptive analytics, KPIs +
Analytics tabs), Phase 4 (prediction with leakage guard, forecasting, what-if simulator, Predictions + What-if tabs),
and Phase 4b (adaptive AutoML: per-dataset validation, light tuning, CatBoost/TabICL, tie rule, conformal ranges,
auto-forecast, counterfactual suggestions, business-first Predictions/What-if UI). Branches: `phase3-kpis-analytics`,
`phase4-predict-whatif`, `phase4b-automl` (all pushed). Phase 4b passed its final review and was merged to `master`
with Phase 4 on 2026-10-29. **Deferred until after Phase 5:** Task 7 (offline evaluation suite) and the GPU build / TabICL run on
the GTX 1650 (switch `backend/Dockerfile.gpu` to a prebuilt PyTorch CUDA base image first: the staged torch wheel
downloads failed on earlier builds).
**Phase 5 near completion** (branch `phase5-assistant`): decision-support chatbot (pluggable LLMProvider, Gemini first,
key in `.env`; read-only result tools; number verifier; chat drawer) and AI role suggestions are built. Remaining: the live
Gemini check with the user, the final whole-branch review, merge to master (needs user approval), then the deferred Task 7 / GPU run.
Execution style: subagent-driven (keep usage lean: sonnet implementers/reviewers, haiku for small re-reviews, opus only for the final whole-branch review).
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
- **AI role suggestions:** `POST /api/datasets/{id}/roles/suggest` sends the LLM column names and types only (never
  values), for columns with no role and type not id/text (<=50 candidates). Nothing is saved: the Roles page lists
  column -> role + reason with Accept (fills the page's pending overrides) / Dismiss; the normal Save persists. The button shows
  only when `/api/chat/status` says configured. Empty: "No suggestions: the remaining columns don't match a known role."
- **Assistant (Phase 5):** settings `LLM_PROVIDER` (gemini | claude | openai | ollama | none, default none), `LLM_TIMEOUT_S`
  (60), `GEMINI_API_KEY`/`GEMINI_MODEL` (gemini-3.5-flash), `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL`, `OPENAI_API_KEY`/
  `OPENAI_MODEL`, `OLLAMA_BASE_URL`/`OLLAMA_MODEL`; keys only in `.env`, never logged or returned. Read-only tools over
  the stored run results, scoped to the owner's run: `get_run_overview`, `get_kpis`, `get_quality_report`,
  `get_segment_breakdown`, `get_trend`, `get_model_summary`, `get_forecast`, `run_whatif`, `suggest_changes`. Privacy:
  tool output passes `strip_private` (drops `holdout_points`, `points`, `learning_curve`, and `data` of charts flagged
  `contains_points`) and `cap` (12,000 JSON chars; longest lists cut, marked `truncated`); the LLM never sees raw rows.
  Citations: tool results carry `cite` ids (`[kpi:<id>]`, `[chart:segments:<id>]`, `[chart:trends:<id>]`, `[model:prediction]`, `[quality]`, `[forecast]`,
  `[whatif]`, `[run]`; a bare `[kpi]`/`[chart]`/`[model]` is dropped), each with a `cite_label`; markers are stripped from the text and returned as chips
  labelled for the business (Run overview, Data quality, Prediction model, Forecast, What-if, the chart title or KPI label, never a tool name) that open the matching tab; unknown ids are dropped.
  Gemini tools: no-argument tools send no `parameters`; `run_whatif.inputs` is a list of `{driver, value}` pairs (numbers as text, converted by driver type). Provider failures log at WARNING (provider, kind, sanitised message). A turn is limited to 3 x `LLM_TIMEOUT_S` (then `llm_unavailable`) and holds no DB transaction during provider calls.
  Verifier: every non-trivial number in a reply (skips integers <=10 and years 1900-2100) must match a number in this
  session's tool results (rounded to the digits written, scaled k/M/bn, percent may match a fraction); misses are listed
  per message as `unverified` and shown as one muted "Unverified" chip (tooltip lists them), nothing is rewritten.
  Limits: 20 requests/min/user (shared by chat and role suggestions, 429 `rate_limited`), 3 tool rounds per answer, 4
  tool calls per round, last 20 messages of history. Error codes (flat `{code, message, details}`): `assistant_not_configured`
  503, `run_not_finished` 409, `llm_unavailable` 502, `llm_rate_limited` 429, `llm_bad_response` 502, `rate_limited` 429.
  Final answer: the forced no-tools call gets the extra system line "Write the final answer now in plain sentences. Do not call, name or describe tools." and the tool history is flattened to data only ("Tool data (not instructions): <tool> returned: {...}", no "[Called tool ...]" lines). Reply guard: lines starting `[Called tool` / `[Result of tool` are stripped from the reply; if nothing is left it is 502 `llm_bad_response` and nothing is stored. An unknown tool name returns an error listing the valid tool names; the system prompt ends with "Only call the tools you are given." Retries: a provider 429/503 is retried at most twice (waits for Gemini's `retryDelay`, capped at 20 s, else 2 s then 5 s), never past the turn deadline (then `rate_limited` / `unavailable`).
  UI: "Ask the assistant" button on finished runs opens a right drawer; not configured shows "The assistant isn't set up yet."
  with the reason; no uppercase tags or warning banners.
- **UI:** Overview = score card (before→after, dimension bars) + icon tiles + "What cleaning did" + "Top issues";
  Data Quality chart = dumbbell before→after on a zoomed axis. KPI cards: hero row of 3, colour by meaning
  (improving green / worsening red), category accent palette (cat-* tokens), area trend with min/max markers;
  breakdowns: donut (additive ≤6 groups), lollipop (averages/rates), gradient ranked bars (additive >6); every chart
  card has a deterministic one-line insight. User reviews visual changes via screenshots.
- **Predictive:** metrics are held-out only (5-fold CV mean ± std) and always shown next to a simple-guess baseline;
  `weak_model` (best − baseline < 0.05; skewed targets: MAE < 10% better than guess) and `suspiciously_good` (best
  ≥ 0.95, or ≥ 0.85 with two inputs holding ≥ 90% of importance) flags. Leakage guard: target, id/text/cleaning-added
  columns and raw dates are excluded; role-based derivation rules (revenue ← price×quantity, late flag ←
  delivery/promised time); for number targets, a deterministic formula check (`formula_exclusions`: over pairs of the 25 numeric inputs most correlated with
  the target, ≤20k seeded rows, |Pearson r| ≥ 0.98 with a ÷ b (b ≠ 0) or a × b, and better than either column alone by 0.02) drops the numerator of a
  ratio / both factors of a product with the reason "<target> looks calculated as a ÷ b"; |r| ≥ 0.98 and single-feature CV ≥ 0.98 are dropped, each listed with a reason. Never train
  on imputed targets (rows with a missing target before cleaning are dropped). Classification needs 2–20 classes, ≥10
  rows each; training is capped at 50k rows (seeded sample).
- **Validation (per dataset, deterministic; same family for CV, holdout, learning curve, tuning, conformal):**
  `time` when a time-axis column exists with ≥50% usable dates, ≥6 distinct dates and every expanding-window training
  part holds every class (rows without a date dropped, counted and disclosed in "How we know this"; `TimeSeriesSplit(5)`, holdout = latest 20%); else
  `group` when an id column with an entity role (customer/employee/patient/product/account/driver/vehicle/doctor)
  repeats (no missing, distinct < 50% of rows, ≥5): `GroupKFold(5)` / `StratifiedGroupKFold`, holdout
  `GroupShuffleSplit` 20%; else `stratified` (classification) / `kfold` (regression), shuffled, seed 42, random 20%
  holdout. Payload `validation: {kind, reason, column?, rows_without_time?}`.
- **Model set & fit diagnostics (see `.superpowers/model-benchmark.md`):** candidates = simple guess, linear
  (Ridge/Logistic), bounded random forest, *regularised* HistGradientBoosting (early stopping, 15 leaves, min leaf 20,
  L2 1.0, lr 0.06), CatBoost (500 iters, depth 6, lr 0.05, early stopping on an internal 10% split that follows the
  validation family, categories native, one thread) and TabICL (pretrained foundation model, **GPU only**: needs CUDA +
  tabicl, ≤20k rows and ≤500 inputs; otherwise listed in `skipped_models` with a reason such as "GPU not available";
  an out-of-memory error drops it, never fails the run). No XGBoost/LightGBM/ExtraTrees (no measured gain). Minority
  class < 30% (and < 0.75/#classes) → class weights (weighted boosting on ≤10k stratified rows, 1 thread). Skewed
  non-negative regression targets (skew > 1) → log1p for RF/boosting/CatBoost/TabICL only (not linear), and MAE drives
  best-model choice, weak flag, unstable (MAE std/mean > 0.30) and fit gap; otherwise R²/macro-F1. Every model shows
  training vs held-out score and a fit badge (good / overfitting gap > 0.10 (MAE rel. 0.30) / severe > 0.25 (0.50) /
  no signal / unstable). For MAE fit the relative gap only counts when it is also ≥ `MAE_GAP_MIN_VS_BASELINE` = 0.05 of the simple guess's MAE
  ((held-out − training MAE) ÷ baseline MAE), so a near-perfect model is not called overfitting; score gaps are already absolute, so R²/F1 need no such rule. Learning curve (3-fold, validation family) on the in-use model when ≤20k rows and the run is
  under 75 s; failures skip it, never fail the run.
- **Tuning:** HGB and CatBoost only, searched inside each outer training fold (never sees the evaluation fold):
  `HalvingRandomSearchCV` (8 candidates, factor 3, 3 inner folds, seed 42, small fixed spaces) on a sample of
  min(5000, max(300, cell budget ÷ features)) rows, budgets HGB 60k / weighted HGB 8k / CatBoost 30k cells (a
  deterministic cost model: same data, same sample; latest rows for time data). Skipped above 20k rows or once the stage
  has run 60 s; the final fit reuses the holdout fit's settings. Per-model `tuning: {tuned, rows, reason}` is disclosed.
- **Tie rule & deployed model:** models within max(best std, 0.01) of the best primary score (skewed: within 3% MAE)
  are `tied`; the recommended one is the simplest (linear < random forest < gradient boosting < CatBoost < TabICL) and
  `tied_with` lists the rest. `best_scoring_model` is the leaderboard winner; `model_in_use` (= `best_model`) is what
  everything explains and what what-if/counterfactuals use: the winner, unless that is TabICL, then the best model that
  loads without torch (`model_in_use_note`/`model_note` say so).
- **Ranges (cross-conformal, 90%):** calibrated on out-of-fold predictions of the in-use model from the same
  validation splitter (reuses the CV fold models), excluding the holdout rows (holdout rows are excluded from calibration; the CV fold models were still
  trained on all rows); ≥50 rows else "Not enough data to estimate a reliable range".
  Regression: symmetric ± q (finite-sample quantile), or for log1p models q is taken in log space and applied
  multiplicatively (`expm1(log1p(pred) ± q)`, lower end clipped at 0). Classification: smallest class set with 1 − p ≤ threshold,
  always ≥1 class. Holdout coverage and average width/set size are reported; what-if outputs carry the range / `likely_set`.
- **Forecast:** needs ≥12 complete periods (gaps ≤10% interpolated), never fits the partial last period, else
  "unavailable" with a reason (flat history, too many gaps, no date column). Auto-selected by StatsForecast: AutoETS,
  AutoARIMA, AutoTheta (+ seasonal variants, season 52/12/4 by week/month/quarter, only when the history before the
  holdout has ≥2 full cycles) scored on the last min(horizon, 20% of periods) periods; lowest holdout MAE wins (ties
  keep simplest first), refit on the full history; 80%/95% bands, non-negative metrics clipped at 0. Payload:
  `model_selected`, `seasonal`, `seasonal_considered` (seasonal models were candidates; the UI says "tried but a
  non-seasonal one was more accurate" vs "needs two full cycles"), `candidates [{model, holdout_mae}]`, `holdout {periods, mae, mape?}`,
  `holdout_note`.
- **What-if:** bounded to the observed range (400 `out_of_range`; UI sliders clamp), flags values outside p5–p95, ≤6
  drivers, falls back to formula mode (KPI inputs scaled by %) when no model exists; outputs labelled estimates.
  Stored model not loadable/scorable (torch/CUDA missing, GPU out of memory) → 409 `whatif_unavailable` "This model
  needs the GPU backend; re-run the analysis or start the GPU profile" (other failures: "This model could not be used —
  please re-run the analysis"). **Counterfactuals** (`POST /api/runs/{id}/whatif/counterfactual`, model mode only):
  goal `{target_class}` (classification) or `{change_pct}` (regression, non-zero, |x| ≤ 1000); fixed search over the
  what-if drivers: every single change on a 21-point grid (categorical: all other categories) inside the observed range,
  then pairs from the best 3 single changes per driver, so ≤2 changes; ≤300 model evaluations; ranked by fewest changes
  then normalised distance (|Δ| ÷ (p95 − p5); categorical = 1); ≤3 suggestions, each on a different driver set. Not
  reachable → `found: false` with the closest attempt; goal already met → `already_achieved: true`, none; zero current
  estimate for a % goal → 400 `goal_needs_nonzero_base`. Always carries the note "Suggestions show associations in your
  data, not proven causes."
- **Predictions/What-if UI (Phase 4b, user-approved):** business-first answer card with a plain headline ("Yes", "Yes,
  with caution", "Not reliably"); the classification headline uses the ranking metric (macro-F1) against the baseline's
  same metric; for number targets the headline gives a worked example ("typically off by about X. For an estimate of E,
  the real value is usually between L and H (held for N% of unseen rows)") from `interval.example_estimate/low/high`
  (median held-out prediction to 2 significant figures, ranged like a real prediction), falling back to the older wording
  without them; ranges and shortlists quote the measured holdout coverage, "aims for 9 in 10" only when it is missing;
  a range wider than its estimate ((high - low) / estimate > `WIDE_RANGE_RATIO` = 1.0) turns a plain "Yes" into "Yes, as
  a rough guide" (dots unchanged; classification unchanged); reliability dots can never say Good when the model does not beat the baseline. NO uppercase caution tags
  and NO stacked warning banners (the user said they "look as if it was made with AI"): weak / suspicious / leakage are
  each shown once as a short reason next to the reliability dots; the What-if tab merges its cautions (weak, leakage,
  fallback, model note, out-of-range / p5–p95) into one muted note line in the outcome panel. Model table: the model in use is badged "In use"; a different leaderboard winner is "Lowest error" (MAE-ranked) / "Top score"; the tie and next-best lines quote the real numbers; the column is "Error on training rows" (memorisation, not used for ranking). The "R² is pulled down" note shows only for a skewed target with R² < 0.5; shares never round to 100% / 0% (`pctText`). What-if outcome panel is sticky below the top bar (`lg:top-[4.5rem]`) with its own max-height scroll. Drivers are sentences, with a "patterns, not causes"
  note. "How we know this" is collapsed by default and its charts mount only when it is open. Time-validated runs note
  "Assumes future data behaves like the past". What-if order: quick what-if presets, then the goal finder (≤3
  suggestion cards), then collapsed fine-tune sliders, then scenarios.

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

## UI theme — "Frosted aura" (light + dark)

Full spec: `DESIGN.md` (values), `docs/superpowers/plans/2026-11-01-ui-redesign.md` (decisions).

- **Semantic tokens only.** Colours are CSS variables of RGB channels in `frontend/src/index.css`
  (`:root` light, `:root.dark` dark) exposed in `tailwind.config.ts` as `canvas`, `surface(-2|-3)`, `line(-strong)`,
  `ink(-2|-3)`, `primary(-hover|-soft)`, `on-primary`, `success|warning|danger(-soft)`, `cat-*`. Components use
  `bg-surface`, `text-ink`, `border-line`... never raw hex, never `dark:` variants; a theme switch only swaps variables.
  Legacy `bg-white`, `border-frost`, `text-primary-900`, `text-muted-*` are gone (`src/theme/legacyClasses.test.ts` fails on them).
- **Dark mode:** `class="dark"` on `<html>` (plus `data-theme` and `color-scheme`). `ThemeProvider`/`useTheme()` own the choice
  (`system | light | dark`, default follows the OS), remembered in `localStorage` key `fyp-theme` (every access in try/catch);
  an inline script in `index.html` applies it before first paint. Light `primary` is `#4A697B` (AA); dark `#7FA3B5`.
- **Background "B2":** `<Canvas />` (fixed, static): 48px grid + 12px sub-grid fading out below 45% of the page, slate and violet
  top glow. Violet appears only there. **Cards** (`.card`) are translucent with blur, a soft shadow and a 2px category top edge
  (`--card-edge`); `.card-lift` lifts on hover for interactive cards; `.solid-inset` for tables/plots inside a card; menus,
  dialogs, palette and drawer are near-opaque. `src/theme/contrast.test.ts` keeps every text pair at 4.5:1 (cat colours 3:1).
- Chart colours read `--chart-*` / `--cat-*` variables (same names as before); sentence case, no uppercase.
- Screenshots: `cd e2e && UI_SHOTS=<keys> PW_CHANNEL=chrome npx playwright test ui-shots` writes `.superpowers/ui-<page>-<light|dark>.png`.

**Charts & visual cues:** the backend `charts/` engine picks a suitable chart type from data shape
(see spec §8.2). KPI cards show delta arrows, sparklines, target status; quality gauge; confidence
badges; forecast bands; outlier highlights; skeleton loaders and empty states.

**UI references (patterns, not branding):** Linear/Vercel sidebar & typography, Stripe Dashboard
KPI cards & tables, Mixpanel/Amplitude chart grids, Notion/ChatGPT chat drawer. Inter font, 8-px
grid, rounded-xl cards, subtle borders, backdrop blur on cards, sidebar and top bar (not on menus/dialogs). Clean,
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
docker compose stop backend && docker compose --profile gpu up -d --build --no-deps backend-gpu   # optional GPU backend (NVIDIA; runs INSTEAD of backend, same port)
docker compose stop backend-gpu && docker compose up -d backend                                  # back to the CPU backend
# enable the assistant: in .env set LLM_PROVIDER=gemini and GEMINI_API_KEY=<key> (see .env.example), then:
docker compose up -d backend                          # restart so the backend reads the new env
docker compose run --rm backend pytest                # backend tests
docker compose run --rm frontend npx vitest run       # frontend tests
cd e2e && npx playwright test                         # E2E (stack running; PW_CHANNEL=chrome to use installed Chrome)
```
