# AI Analytics Platform — Design Spec

Date: 2026-10-20 · Status: awaiting user review · Context: Final Year Project

## 1. Goal

A web platform where a signed-in user uploads a business dataset, selects its niche, chooses analysis
features from a checklist, and receives: cleaned data, a data quality report, niche-relevant KPIs,
interactive dashboards with suitable charts, predictive analytics, a what-if simulator, and a
decision-support chatbot. Every number shown or spoken is computed by deterministic code — the
platform never fabricates figures.

**Success criteria**
- A user can go from login → upload → results dashboard for any of the sample datasets with no errors.
- Every KPI on screen is traceable to a formula, the columns used, and a row count.
- KPIs whose required columns are absent are shown as "not available — missing X", never estimated.
- The chatbot's numeric claims are verified against tool results; unverified numbers are flagged.
- No user can read another user's datasets, runs, or chats (enforced and tested).
- UI follows the Frosted aura theme and the UI reference conventions in §8.

**Out of scope (YAGNI)**: files > 50 MB, JSON/DB-connection ingestion, multi-user teams/sharing,
cloud deployment, Celery/Redis, real-time collaboration, mobile apps.

## 2. Stack

| Layer | Choice |
|---|---|
| Frontend | React 18 + TypeScript (Vite), Tailwind CSS, Recharts, React Router, TanStack Query, lucide-react icons |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, pandas, scikit-learn, statsmodels |
| Database | PostgreSQL 16 (results as JSONB) |
| Auth | argon2id (argon2-cffi), PyJWT, slowapi rate limiting |
| Encryption | cryptography (Fernet) for files at rest |
| LLM | Pluggable provider: Claude, OpenAI, Gemini, Ollama |
| Run | Docker Compose: `frontend`, `backend`, `db`; volume for encrypted files |
| Tests | pytest, Vitest + React Testing Library, Playwright |

## 3. Architecture

```
React SPA ──HTTPS/JSON──► FastAPI
  access JWT in memory       ├─ auth/      register, login, refresh, logout, lockout, rate limit
  refresh = httpOnly cookie  ├─ datasets/  upload, validate, encrypt, profile, role overrides
                             ├─ pipeline/  profile → clean → quality → kpis → analytics → models
                             ├─ niches/    YAML KPI templates + synonym dictionaries
                             ├─ charts/    chart recommendation engine (§8.2)
                             ├─ simulate/  what-if scenarios
                             ├─ chat/      LLMProvider interface, adapters, read-only tools, number verifier
                             ├─ runs/      job queue (thread pool) + status + history
                             └─ audit/     security event log
                             │
                     PostgreSQL + encrypted file store (per-user directories)
```

**Job execution**: a submitted analysis creates an `analysis_runs` row (`queued`). A bounded
`ThreadPoolExecutor` (size from config, default 2) executes the pipeline, updating `status`,
`current_stage`, and `progress`. On startup, runs left in `running` are marked `failed`
("interrupted by restart"). Frontend polls `GET /runs/{id}` every 2 s while not terminal.
Statuses: `queued | running | done | partial | failed`.

## 4. Data model

| Table | Columns | Notes |
|---|---|---|
| `users` | id UUID PK, email UNIQUE (lowercased), password_hash, full_name, created_at, last_login_at, failed_login_count, locked_until | Lock 15 min after 5 failed logins |
| `refresh_tokens` | id, user_id FK, token_hash, family_id, expires_at, revoked_at, user_agent, ip | Rotate on refresh; reuse of revoked token revokes entire family |
| `datasets` | id, owner_id FK, original_name, stored_path, cleaned_path, niche, row_count, col_count, size_bytes, file_hash, created_at | Files Fernet-encrypted |
| `dataset_profiles` | dataset_id PK/FK, columns JSONB, role_overrides JSONB, capabilities JSONB | Drives checklist |
| `analysis_runs` | id, owner_id FK, dataset_id FK, features TEXT[], status, current_stage, progress INT, error TEXT, created_at, started_at, finished_at | Index `(owner_id, created_at DESC)` for sidebar log |
| `run_results` | id, run_id FK, module, payload JSONB, created_at | UNIQUE(run_id, module) |
| `trained_models` | id, run_id FK, kind (`supervised`/`forecast`), target, algorithm, metrics JSONB, feature_schema JSONB, model_path | joblib file, encrypted |
| `whatif_scenarios` | id, run_id FK, name, inputs JSONB, outputs JSONB, created_at | Saved scenarios |
| `chat_sessions` | id, owner_id FK, run_id FK, provider, created_at | |
| `chat_messages` | id, session_id FK, role, content, tool_calls JSONB, verification JSONB, created_at | |
| `audit_log` | id, user_id FK NULL, action, ip, metadata JSONB, created_at | login, login_failed, register, upload, delete, export, logout |

All FKs from user-owned data cascade on delete; dataset deletion also removes files from disk.
Schema managed by Alembic migrations only.

## 5. Security & privacy

- argon2id password hashing; password policy: ≥ 10 chars, not all one character class.
- Access JWT 15 min (HS256, secret from env), held in memory client-side. Refresh token 7 days in
  httpOnly, Secure, SameSite=Strict cookie; stored server-side only as a hash.
- Rate limits: login 5/min/IP, register 3/min/IP, chat 20/min/user.
- Ownership: every data query filters by `owner_id = current_user.id`; non-owned IDs return 404.
- Uploads: extension allow-list (.csv, .xlsx, .xls), magic-byte check, 50 MB cap, generated
  filenames under `/data/{user_id}/`, filename sanitization, CSV-injection neutralization on export.
- Files and model artifacts Fernet-encrypted; key from env (`FILE_ENCRYPTION_KEY`).
- LLM never receives raw rows — only aggregates and computed results. Optional column-name masking.
- CORS restricted to frontend origin; security headers (CSP, X-Content-Type-Options, X-Frame-Options,
  Referrer-Policy). Pydantic validation for all inputs. Uniform error shape `{code, message, details}`.
- Secrets in `.env` (git-ignored); `.env.example` committed. No secrets or dataset contents in logs.
- "Delete my data" (all datasets/runs/chats) and "Delete account" in Settings; both audited.

## 6. Pipeline

Each stage: `run(df, ctx) -> StageResult(payload, warnings)`; stages are isolated — one failing
marks the run `partial`, others still complete.

### 6.1 Profiling (on upload)
- Type inference by parse-success ratio (≥ 95%): numeric, datetime, categorical, boolean, text, id.
- Semantic roles (e.g. `date`, `revenue`, `cost`, `quantity`, `customer_id`, `employee_id`,
  `delivery_time`, `promised_time`, `status`, `department`, `salary`) via niche synonym dictionary +
  value plausibility checks; each with confidence 0–1. Roles below 0.6 confidence are left unmapped.
- User reviews and can override roles before running (stored in `role_overrides`).
- Capabilities: `has_datetime`, `has_numeric_target`, `has_categorical_target`, `min_rows_for_ml`
  (≥ 100 rows), `has_segments`; each checklist feature declares the capabilities it needs.

### 6.2 Cleaning (every action logged)
- Normalize column names; trim whitespace; normalize category case/whitespace variants.
- Type coercion: dates, numeric strings, currency symbols, percentages.
- Drop exact duplicate rows.
- Missing values: < 5% → median (numeric) / mode (categorical); 5–40% → impute + `<col>_was_missing`
  flag; > 40% → drop column (reported).
- Outliers flagged via IQR (1.5×) — not removed; `is_outlier_<col>` flags stored.
- Output: cleaned file (encrypted) + cleaning log `[ {action, column, rows_affected, detail} ]`.

### 6.3 Data quality analyser
Scores 0–100 for completeness, uniqueness, validity, consistency, timeliness (only if a date role
exists), plus a weighted overall score; per-column issue list; before vs. after cleaning comparison.

### 6.4 KPI engine
- Niches: Sales/Retail, Delivery Logistics, HR/Employee, Finance, Marketing, Healthcare Ops, Other.
- Each niche is a YAML file: `synonyms` (role → name patterns) and `kpis`, each with `id`, `label`,
  `formula`, `required_roles`, `unit`, `format`, `direction` (higher_is_better | lower_is_better),
  optional `group_by_role`, optional `target` threshold for visual status.
- Formulas use a restricted expression language parsed into an AST (aggregates `sum, mean, median,
  count, count_distinct, min, max`, arithmetic, comparisons, boolean filters). No `eval`.
- Computed only when all required roles are mapped; otherwise `{status: "unavailable", missing: [...]}`.
- Each result records `value, formula, columns_used, row_count`, and, if a date role exists, the
  period-over-period delta and a sparkline series.
- "Other" niche: generic KPIs (row count, numeric totals/means, growth rate over time, top categories).

### 6.5 Descriptive analytics (per selected feature)
Distributions, correlation matrix, segment breakdowns, time trends + seasonality, top/bottom N.

### 6.6 Predictive analytics
- Supervised: user picks target (or accepts suggestion); auto classification vs regression;
  compares baseline (mean / majority), linear/logistic regression, random forest, gradient boosting
  with 5-fold CV; best model persisted. Reports metrics (R²/MAE/RMSE or accuracy/F1/ROC-AUC),
  feature importance, and a `weak_model` flag if improvement over baseline < 5%.
- Forecasting: requires date role; Holt-Winters exponential smoothing on the aggregated metric,
  horizon selectable, with prediction intervals; holdout error reported.
- Disabled below 100 rows (reason shown).

### 6.7 What-if simulator
- Model-based: top ≤ 6 drivers by importance become sliders (numeric, bounded to observed min–max)
  or selects (categorical). Baseline = medians/modes. Shows predicted outcome, delta vs baseline,
  and an extrapolation warning near or beyond observed bounds. Scenarios saveable and comparable.
- Formula-based fallback (no model): percentage adjustments on KPI input roles (e.g. cost +10%)
  recomputed deterministically through the KPI engine.

## 7. Chatbot

- `LLMProvider` interface: `chat(messages, tools) -> LLMResponse` (text + tool calls). Adapters:
  **Claude, OpenAI, Gemini, Ollama**, selected by `LLM_PROVIDER` env var with per-provider key/model
  env vars. Shared tool schema translated per adapter.
- A chat session is bound to one run. Read-only tools: `get_kpis`, `get_quality_report`,
  `get_segment_breakdown(dimension, metric)`, `get_trend(metric)`, `get_model_summary`,
  `run_whatif(inputs)`.
- System prompt: numbers only from tool results; say "not available" otherwise; cite KPIs used;
  state uncertainty; recommendations must reference evidence.
- Number verifier: extract numbers from the final reply and match (with rounding tolerance) against
  values returned by tools in the session; unmatched numbers stored in `verification` and shown
  with "⚠ unverified" in the UI. Replies show citation chips linking to the cited KPIs/charts.
- No provider configured → chat panel shows a setup notice; rest of platform unaffected.

## 8. UI/UX

### 8.1 Theme — Frosted aura (mandatory)
Tailwind tokens: `primary #5C7E8F`, `muted #A2A2A2`, `frost #D4DDE2`, `white #FFFFFF`. Derived
tints/shades of these (e.g. primary-50…900 generated from `#5C7E8F`) are allowed for hover states and
chart series. Semantic status colors (success/warning/danger) are used **only** for visual cues, in
desaturated tones that harmonize with the palette. No raw hex in components.

### 8.2 Chart recommendation engine (`charts/`)
Backend picks the chart type from the data shape so the frontend renders suitable visuals:

| Data shape | Chart |
|---|---|
| Metric over time | Line / area (with forecast band when available) |
| Metric by category (≤ 12 categories) | Horizontal bar, sorted |
| Metric by category (> 12) | Top 10 bar + "Other" |
| Part-to-whole (≤ 6 parts) | Donut |
| Distribution of numeric | Histogram + box plot |
| Two numerics | Scatter (with trend line) |
| Correlation matrix | Heatmap |
| Category × category | Stacked bar or heatmap |
| Funnel-like ordered stages | Funnel |
| Single KPI | KPI card with sparkline |
| Model drivers | Horizontal importance bar |

Each chart payload: `{type, title, x, y, series, data, unit, annotations}`. Charts support hover
tooltips, legend toggles, filters, and export (PNG/CSV).

### 8.3 Visual cues
- KPI cards: value, unit, period-over-period delta with ▲/▼ arrow coloured by `direction`
  (good = success tone, bad = danger tone), sparkline, status dot vs target.
- Quality score as a radial gauge; per-dimension coloured bars; severity badges on issues.
- Confidence badges on column roles (high / medium / low).
- Outlier points highlighted on charts; forecast intervals as shaded bands; extrapolation warnings.
- Unavailable KPIs as muted cards with reason text; "⚠ unverified" chips in chat.
- Run status dots in sidebar log (queued grey, running animated primary, done success, failed danger).
- Skeleton loaders while fetching; empty states with a clear next action.

### 8.4 UI reference conventions
Borrow proven patterns (not branding) from popular products, rendered in the Frosted aura palette:
- **Linear / Vercel**: collapsible icon sidebar, compact typography, command-like clarity, subtle
  borders over heavy shadows.
- **Stripe Dashboard**: KPI cards with deltas and sparklines, clean data tables, generous whitespace.
- **Mixpanel / Amplitude**: chart cards with titles, filters and time-range controls in a grid.
- **Notion / ChatGPT**: chat drawer with clear message bubbles and inline citations.
- Typography: Inter; 8-px spacing grid; rounded-xl cards; light frosted-glass effect
  (`backdrop-blur` over frost tint) for the sidebar and top bar only.

### 8.5 Screens
1. Login / Register — centred card on frost background, password-strength meter.
2. Upload — drag-and-drop, niche cards with icons, first-20-rows preview.
3. Column roles review — detected roles with confidence badges, editable.
4. Feature checklist — grouped; unsupported features disabled with reason tooltip.
5. Run progress — stage stepper + progress bar.
6. Results dashboard — tabs: Overview, Data Quality, Cleaning Report, Analytics, Predictions, What-If.
7. Chat drawer on results page.
8. Datasets list; Settings & Privacy (delete data / account).

Sidebar (collapsible to icons): New Analysis, Datasets, Dashboard, Chat, Recent Runs log
(status dot, dataset name, niche, relative time; click to reopen), Settings & Privacy, Logout.

## 9. Error handling
- Uniform API error shape `{code, message, details}`; specific upload errors (size, type, parse).
- Stage isolation → `partial` runs show completed modules plus readable per-stage errors.
- Frontend: error boundaries, toast notifications, silent token refresh with redirect to login on failure.

## 10. Testing
- pytest: unit tests per pipeline stage with fixture datasets per niche (including dirty data);
  KPI engine refusal when roles missing; formula parser (valid/invalid/malicious input); chart
  recommender mapping; auth (hashing, rotation, reuse detection, lockout); ownership isolation;
  number verifier; LLM adapters with mocked SDKs. API tests against a test Postgres.
- Vitest + RTL for key components (KPI card, checklist, sidebar).
- Playwright E2E: register → login → upload sample → run → dashboard renders.
- `samples/` ships one demo dataset per niche.

## 11. Build phases
1. Scaffold + Docker + auth + upload/profile + app shell (sidebar, theme).
2. Cleaning + data quality + run queue + sidebar log.
3. KPI engine + niche templates + chart engine + dashboards.
4. Predictive analytics + what-if simulator.
5. Chatbot (provider interface, 4 adapters, tools, verifier).
Each phase ends with a working, demoable app and passing tests.

## 12. Amendment (2026-10-20): multi-niche datasets & richer column understanding

Trigger: user feedback — real logistics dataset (63 columns) had only 11 columns mapped; user wants to
pick multiple niches.

- **Multiple niches:** a dataset has `niches: list[str]` (1–3 distinct valid ids; first = primary).
  Synonyms (and, in Phase 3, KPI libraries) are the union of the selected niches plus `other`.
- **Richer role vocabulary (~75 roles):** specific date roles (`pickup_date`, `delivery_date`,
  `ship_date`, `hire_date`, `admission_date`, `discharge_date`, `due_date`), logistics/ops roles
  (`weight`, `delay`, `stops`, `emissions`, `latitude`, `longitude`, `vehicle_type`, `carrier`,
  `weather`, `traffic`, `priority`, `city`, `warehouse`, `route`), satisfaction/utilisation/score
  roles, marketing funnel roles, HR/finance/healthcare roles, more id roles, and boolean flag roles
  (`late_flag`, `return_flag`, `attrition_flag`, `churn_flag`, `readmitted_flag`, `holiday_flag`).
- **Multi-column roles:** a role may declare `multi: true` (`cost`, `latitude`, `longitude`, `city`);
  every confident column gets it, and overrides of a multi role never unmap other holders.
  All other roles stay one-column-per-role.
- **Column usage:** every column gets `usage` ∈ `kpi_role` (has a role) | `measure` (numeric) |
  `dimension` (categorical) | `flag` (boolean) | `time` (datetime) | `excluded` (id/text without a
  role). Unmapped measures/dimensions/flags/times ARE used by generic analytics, prediction and
  what-if (Phases 2–4); only `excluded` columns are ignored. The roles review UI groups columns by
  usage so nothing important looks discarded.
- **AI role suggestions** (LLM proposes roles for still-unmapped columns from names + types only,
  user confirms) are deferred to Phase 5, when the `LLMProvider` exists. Never auto-applied.
