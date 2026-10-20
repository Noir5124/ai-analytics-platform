# Phase 2 — Feature Checklist, Run Queue, Cleaning & Data Quality Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After reviewing roles, the user ticks features on a capability-aware checklist and starts a run; a background worker cleans the data and produces a before/after data-quality report; the user watches progress and reads Overview / Data Quality / Cleaning Report tabs; the sidebar lists recent runs.

**Architecture:** New backend module `app/runs/` (models, features registry, executor, service, router) and pipeline stages `app/pipeline/{stages,clean,quality}.py`. Each run gets its own encrypted cleaned file. Frontend adds a checklist page, a run page (progress → result tabs), and wires the sidebar's Recent Runs.

**Tech Stack:** unchanged (Recharts for the quality gauge/bars).

**Spec:** `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md` §3 (job execution), §4 (`analysis_runs`, `run_results`), §6 (stage isolation), §6.2, §6.3, §8.3, §8.5 (screens 4–6), §9, §12. Obey `CLAUDE.md`.

## Global Constraints

- Run statuses exactly: `queued | running | done | partial | failed`. Frontend polls `GET /api/runs/{id}` every 2 s while not terminal.
- `ThreadPoolExecutor` size from setting `RUN_WORKERS` (default 2). On startup, runs left `queued` or `running` are marked `failed` with error `"interrupted by restart"`.
- Stage isolation: a failing stage records its error and the run ends `partial`; other stages still run (unless they depend on the failed stage's output — quality depends on cleaning's DataFrame; if cleaning fails, quality runs on the raw coerced frame and records a warning).
- Every runs query is owner-scoped; non-owned/malformed ids → 404 `not_found`. Deleting a dataset cascades its runs, results and run files.
- Cleaning never renames columns (roles are keyed by column name) and never touches `excluded` columns (ids/text) except whitespace trimming of string values.
- Cleaning thresholds: missing < 5% → median (numeric) / mode (categorical, boolean); 5–40% → same imputation + boolean column `<col>_was_missing`; > 40% → drop column. Datetime columns are never imputed (missing count reported). Outliers: IQR 1.5× on numeric non-id columns except roles `latitude`/`longitude`; add boolean `is_outlier_<col>` only for columns with ≥ 1 outlier; never remove rows for outliers.
- Cleaning action names exactly: `trim_whitespace, normalize_categories, coerce_type, drop_duplicates, impute_median, impute_mode, add_missing_flag, drop_column, report_missing_dates, flag_outliers`. Each action `{action, column (str|null), rows_affected (int), detail (str)}`.
- Quality dimensions exactly `completeness, uniqueness, validity, consistency, timeliness`; scores 0–100 rounded to 1 decimal; overall weights completeness .30, validity .25, uniqueness .20, consistency .15, timeliness .10 (re-normalised when timeliness is absent — no time columns). Issue severity: `< 5%` low, `5–20%` medium, `> 20%` high.
- Feature ids exactly: `data_quality, kpis, distributions, correlations, segments, trends, top_bottom, prediction, forecast, whatif`. Phase 2 implements only `data_quality` (cleaning always runs and is not a selectable feature). Unimplemented features show as "Coming in a later update" and cannot be submitted.
- Results never contain raw rows — only aggregates/counts/column names (privacy principle; Phase 5 chat reads these).
- Theme tokens only; status colours: queued muted, running primary (animated), done success, partial warning, failed danger.

## Review Focus

1. **Large real dataset (25k rows × 63 cols)** — a run must finish well under a minute. → Task 3 test `test_clean_performance_50k_rows` (50k × 60 synthetic, < 20 s in container).
2. **Backend restart mid-run** → run shows `failed: interrupted by restart`, not stuck "running" forever. → Task 1 test `test_startup_marks_interrupted_runs_failed`.
3. **Dataset deleted while its run is executing** — worker exits quietly, no crash/log spam, no orphan cleaned file. → Task 1 test `test_worker_tolerates_deleted_dataset`.
4. **Numeric column full of text after coercion (all NaN)** — no crash; counted as invalid; >40% missing → dropped with reason. → Task 2 test `test_unparseable_numeric_column_dropped`.
5. **Dataset with no time columns** — timeliness omitted (not 0), overall re-normalised. → Task 3 test `test_quality_without_time_columns`.

---

### Task 1: Runs model, feature registry, executor, runs API

**Files:**
- Create: `backend/app/runs/{__init__,models,features,executor,service,schemas,router}.py`, `backend/app/pipeline/stages.py`, `backend/alembic/versions/0004_analysis_runs.py`
- Modify: `backend/app/main.py` (router + startup recovery + executor shutdown), `backend/app/core/config.py` (`RUN_WORKERS: int = 2`), `backend/app/datasets/service.py` (delete also removes run files), `backend/tests/conftest.py`
- Test: `backend/tests/runs/test_features.py`, `test_runs_api.py`, `test_executor.py`

**Interfaces:**
- Produces:
  - `AnalysisRun`: `id UUID`, `owner_id FK users CASCADE`, `dataset_id FK datasets CASCADE`, `features TEXT[]`, `status str`, `current_stage str|null`, `progress int (0–100)`, `error text|null`, `stage_errors JSONB default {}`, `cleaned_path str|null`, `created_at`, `started_at|null`, `finished_at|null`; index `(owner_id, created_at DESC)`.
  - `RunResult`: `id`, `run_id FK CASCADE`, `module str`, `payload JSONB`, `created_at`; `UNIQUE(run_id, module)`.
  - `features.py`: `FEATURES: list[FeatureSpec]` with `FeatureSpec(id, label, description, group, requires: tuple[str,...], available: bool)`; groups `quality | kpis | descriptive | predictive`. Requirements: `trends`→`has_datetime`; `forecast`→`has_datetime, min_rows_for_ml`; `prediction`→`min_rows_for_ml` and (`has_numeric_target` or `has_categorical_target`); `segments`→`has_segments`; `whatif`→`min_rows_for_ml`; others none. Only `data_quality` has `available=True`. `evaluate_features(capabilities: dict) -> list[dict]` → `{id,label,description,group,available,supported,reason}` where `reason` is human copy e.g. `"Needs a date column"`, `"Needs at least 100 rows"`, `"Coming in a later update"`, else null.
  - `stages.py`: `@dataclass StageContext(columns: dict, niches: list[str], run_id: UUID, raw_df: pd.DataFrame | None = None, warnings_from: dict[str, str] = {})` (executor sets `raw_df` to the frame as read, and records failed upstream stages in `warnings_from` so later stages can warn), `@dataclass StageResult(payload: dict, warnings: list[str] = [], df: pd.DataFrame | None = None)`, `Stage = Callable[[pd.DataFrame, StageContext], StageResult]`, and `PIPELINE: list[tuple[str, Stage, str]]` = `(module_name, stage_fn, stage_label)`; Task 1 ships it empty — Tasks 2–3 append `("cleaning", ..., "Cleaning")`, `("quality", ..., "Data quality")`.
  - `executor.py`: `submit_run(run_id: UUID) -> None` (submits to module-level pool); `execute_run(run_id: UUID, session_factory=SessionLocal) -> None` — loads run + dataset + effective columns (returns quietly if run/dataset gone), decrypts and reads raw frame, runs `PIPELINE` in order passing each stage's `df` forward, writes one `RunResult` per stage, updates `current_stage`/`progress` (evenly spaced) and commits after each stage, records stage exceptions in `stage_errors[module] = "<ExceptionType>: <message without data>"` and continues; final status `done` / `partial` (any stage error) / `failed` (could not load data). Stores the final DataFrame as encrypted CSV → `cleaned_path`. `recover_interrupted_runs(session_factory) -> int`. `shutdown()`.
  - Tests run stages inline: fixture `inline_runs` patches `submit_run` to call `execute_run` synchronously with the test session factory.
  - Endpoints (prefix `/api`, auth, owner-scoped):
    - `GET /datasets/{id}/features` → `list[FeatureOut]`.
    - `POST /runs` body `{dataset_id, features: list[str]}` → 201 `RunOut`; 400 `feature_unavailable` (details: feature ids) if any id unknown, not available, or not supported; empty list → 400 `no_features`.
    - `GET /runs?limit=20` (max 50) → newest first `list[RunSummary{id, dataset_id, dataset_name, niches, status, progress, created_at, finished_at}]`.
    - `GET /runs/{id}` → `RunOut{...summary, features, current_stage, stages: [{module,label,status: pending|running|done|failed}], error, stage_errors}`.
    - `GET /runs/{id}/results` → `{module: payload}`; 409 `run_not_finished` while queued/running.

- [ ] **Step 1: Write failing tests:**

```python
def test_features_reflect_capabilities():
    out = {f["id"]: f for f in evaluate_features({"has_datetime": False, "min_rows_for_ml": True, "has_numeric_target": True,
                                                   "has_categorical_target": False, "has_segments": True})}
    assert out["data_quality"]["supported"] and out["data_quality"]["available"] and out["data_quality"]["reason"] is None
    assert out["trends"]["supported"] is False and out["trends"]["reason"] == "Needs a date column"
    assert out["kpis"]["available"] is False and out["kpis"]["reason"] == "Coming in a later update"

def test_create_run_executes_pipeline_inline(client, inline_runs, uploaded_dataset): # PIPELINE monkeypatched with a stub stage
    r = client.post("/api/runs", json={"dataset_id": ds, "features": ["data_quality"]}, headers=h)
    assert r.status_code == 201
    run = client.get(f"/api/runs/{r.json()['id']}", headers=h).json()
    assert run["status"] == "done" and run["progress"] == 100

def test_failing_stage_makes_run_partial(...)       # stub stages [ok, boom, ok] → partial, 2 results, stage_errors has boom's module, no data in message
def test_unavailable_feature_rejected(...)          # ["kpis"] → 400 feature_unavailable
def test_no_features_rejected(...)                   # [] → 400 no_features
def test_runs_owner_scoped(...)                      # other user: GET run/results → 404; list excludes
def test_results_409_while_running(...)              # run row status running → 409 run_not_finished
def test_list_runs_newest_first_with_dataset_name(...)
def test_startup_marks_interrupted_runs_failed(db): # rows queued+running → recover → failed, error "interrupted by restart"
def test_worker_tolerates_deleted_dataset(...)      # delete dataset, then execute_run(run_id) → returns, no exception, no file written
def test_dataset_delete_removes_run_files(...)       # cleaned_path file gone after dataset delete
```

- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/runs -v` → FAIL.
- [ ] **Step 3:** Implement; migration via autogenerate → `0004_analysis_runs.py`; `alembic check` clean.
- [ ] **Step 4:** Full backend suite → PASS.
- [ ] **Step 5:** Commit `feat: analysis runs, feature registry, background executor, runs API`.

---

### Task 2: Cleaning stage

**Files:**
- Create: `backend/app/pipeline/clean.py`
- Modify: `backend/app/pipeline/stages.py` (append cleaning to `PIPELINE`)
- Test: `backend/tests/pipeline/test_clean.py`

**Interfaces:**
- Consumes: `StageContext`, `StageResult`, effective column dicts (`type`, `role`, `usage`), `parse_numeric` from `pipeline/parsing.py`, `ROLES`.
- Produces: `clean_dataframe(df: pd.DataFrame, columns: dict) -> tuple[pd.DataFrame, list[dict]]` and `cleaning_stage(df, ctx) -> StageResult` with payload `{"rows_before", "rows_after", "cols_before", "cols_after", "actions": [...], "dropped_columns": [..], "added_columns": [..], "summary": {action_name: total_rows_affected}}` and `df` = cleaned frame. Order of operations: trim_whitespace → coerce_type → normalize_categories → drop_duplicates → missing handling (impute/flag/drop, report_missing_dates) → flag_outliers.
- `normalize_categories`: within each `dimension`/categorical column, values that are equal after `strip().casefold()` and whitespace-collapse are unified to the most frequent original spelling; rows_affected = rows changed.
- `coerce_type`: numeric → `parse_numeric`; datetime → `pd.to_datetime(errors="coerce", format="mixed")`; boolean → map {true,yes,y,1}/{false,no,n,0} case-insensitive; rows_affected = values that changed representation or became null (detail says how many became null).

- [ ] **Step 1: Write failing tests** (small hand-built frames + effective-column dicts):

```python
def test_trims_and_normalizes_categories():
    # status: [" Delivered", "delivered", "Delivered", "LATE "] → all "Delivered" variants unified to "Delivered", "LATE"→"LATE"
def test_coerces_currency_and_percent():          # "$1,200" → 1200.0, "45%" → 45.0 ; action coerce_type with rows_affected
def test_drops_exact_duplicates():                 # 2 identical rows → 1; action drop_duplicates rows_affected 1
@pytest.mark.parametrize("missing_pct,expected", [(0.02, ["impute_median"]), (0.20, ["impute_median", "add_missing_flag"]), (0.50, ["drop_column"])])
def test_missing_value_thresholds(missing_pct, expected): ...
def test_categorical_imputed_with_mode(): ...
def test_datetime_missing_reported_not_imputed():  # NaT stays; action report_missing_dates
def test_excluded_columns_untouched():             # id column with missing values unchanged (only whitespace trimmed)
def test_outliers_flagged_not_removed():           # 1 extreme value → is_outlier_<col> added, row count unchanged
def test_lat_long_not_outlier_flagged():
def test_columns_never_renamed():
def test_unparseable_numeric_column_dropped():     # numeric-typed column of text → all NaN after coercion → drop_column, detail mentions "could not be parsed"
def test_clean_performance_50k_rows():             # 50_000 × 60 mixed synthetic frame → cleaning_stage under 20 s
def test_payload_has_no_raw_values():               # json.dumps(payload) contains no sample cell values from the frame
```

- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/pipeline/test_clean.py -v` → FAIL.
- [ ] **Step 3:** Implement vectorised (no per-row Python loops).
- [ ] **Step 4:** Full suite → PASS.
- [ ] **Step 5:** Commit `feat: cleaning stage with logged actions`.

---

### Task 3: Data quality stage

**Files:**
- Create: `backend/app/pipeline/quality.py`
- Modify: `backend/app/pipeline/stages.py` (append quality after cleaning; give quality access to the raw frame via `StageContext.raw_df: pd.DataFrame | None` set by the executor)
- Test: `backend/tests/pipeline/test_quality.py`

**Interfaces:**
- Produces: `quality_scores(df: pd.DataFrame, columns: dict) -> dict` → `{"overall": float, "dimensions": {dim: float}, "issues": [{"column", "issue": "missing|invalid|inconsistent|outliers", "count", "pct", "severity"}], "row_count", "col_count"}`; `quality_stage(df, ctx) -> StageResult` payload `{"before": quality_scores(raw-coerced view), "after": quality_scores(cleaned df), "delta": after.overall − before.overall}` (rounded 1 dp). Excluded columns ignored in all dimensions.
- Definitions (deterministic):
  - completeness = 100 × (1 − missing cells / total cells) over non-excluded columns.
  - uniqueness = 100 × (1 − duplicate rows / rows).
  - validity = 100 × valid non-null values / non-null values, where a value is valid if it parses as the column's type AND satisfies role constraints (`non_negative`, `value_range` from `ROLES`).
  - consistency = 100 × (1 − variant values / non-null values) over categorical columns, where a variant value is one whose `strip().casefold()` form matches a more frequent different spelling.
  - timeliness (only if any datetime column): 100 × dates within [1900-01-01, today + 1 day] / non-null dates.
  - overall = weighted mean per Global Constraints.

- [ ] **Step 1: Write failing tests:** `test_perfect_frame_scores_100`; `test_completeness_counts_missing` (10% cells missing → 90.0); `test_validity_respects_non_negative` (negative `cost` values invalid); `test_consistency_counts_case_variants`; `test_timeliness_future_dates`; `test_quality_without_time_columns` (no `timeliness` key; overall uses re-normalised weights — assert exact value on a crafted frame); `test_issue_severity_bands`; `test_quality_stage_before_after_improves` (dirty frame → cleaning → quality: after.overall ≥ before.overall, delta matches); `test_quality_runs_when_cleaning_failed` (executor-level: cleaning stub raises → quality still produces result with warning "cleaning failed — scored raw data").
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite → PASS; also run a real end-to-end run against `samples/delivery_logistics.csv` via the API in a test (inline executor) asserting `done`, results contain `cleaning` and `quality`, `quality.after.overall >= quality.before.overall`.
- [ ] **Step 5:** Commit `feat: data quality stage with before/after scores`.

---

### Task 4: Frontend — feature checklist, run progress, sidebar recent runs

**Files:**
- Create: `frontend/src/lib/runs.ts`, `frontend/src/pages/AnalyzePage.tsx`, `frontend/src/pages/RunPage.tsx`, `frontend/src/components/runs/{FeatureChecklist,RunProgress,RunStatusDot}.tsx`
- Modify: `frontend/src/App.tsx` (routes `/datasets/:id/analyze`, `/runs/:id`), `frontend/src/pages/RolesReviewPage.tsx` (Continue → `/datasets/:id/analyze`, enabled), `frontend/src/components/layout/{Sidebar,AppShell}.tsx` (Recent Runs from API)
- Test: `frontend/src/components/runs/FeatureChecklist.test.tsx`, `RunProgress.test.tsx`, `frontend/src/components/layout/Sidebar.test.tsx`

**Interfaces:**
- Consumes: Task 1 endpoints.
- Produces:
  - `runs.ts`: types mirroring `FeatureOut`, `RunSummary`, `RunOut`; `getFeatures(datasetId)`, `createRun(datasetId, features)`, `listRuns(limit=10)`, `getRun(id)`, `getRunResults(id)`; `useRun(id)` (TanStack Query, `refetchInterval` 2000 while status ∈ queued|running, else false); `useRecentRuns()` (refetch 5000 while any run active, else 30000); `createRun` invalidates recent runs.
  - `FeatureChecklist({ features, selected, onChange })`: grouped (Quality, KPIs, Descriptive analytics, Predictive) cards with checkboxes; a locked, checked "Cleaning & preprocessing — always runs first" row at top; unsupported/unavailable items disabled with visible reason text and `aria-describedby`; "Coming soon" badge for `available=false`; "Select all available" action.
  - `AnalyzePage`: dataset name + niches header, checklist, primary "Run analysis" (disabled until ≥ 1 selected) → `createRun` → navigate `/runs/:id`; error copy for `feature_unavailable`, `no_features`.
  - `RunProgress({ run })`: vertical stepper from `run.stages` (pending muted, running primary pulse, done success check, failed danger) + progress bar with %.
  - `RunPage`: while queued/running → `RunProgress`; failed → error state with message and "Back to dataset"; done/partial → results placeholder (Task 5 fills tabs) and a warning banner listing `stage_errors` for partial.
  - Sidebar Recent Runs: up to 10 items (`RunStatusDot` + dataset name + primary niche label + relative time), click → `/runs/:id`, active item highlighted; empty state kept when none. Collapsed sidebar shows nothing for this section (unchanged).

- [ ] **Step 1: Write failing tests:** checklist disables `trends` with "Needs a date column" text, shows "Coming soon" on unavailable, locked cleaning row is checked+disabled, "Select all available" selects only available+supported; RunProgress renders stage states and `aria-valuenow`; Sidebar renders recent runs with status dot labels (`aria-label="Status: running"`) and links.
- [ ] **Step 2:** Run `docker compose run --rm frontend npx vitest run` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** vitest + `npx tsc --noEmit` → PASS.
- [ ] **Step 5:** Commit `feat: feature checklist, run progress, and recent runs sidebar`.

---

### Task 5: Frontend — results tabs (Overview, Data Quality, Cleaning Report) + E2E

**Files:**
- Create: `frontend/src/components/results/{QualityGauge,QualityDimensions,QualityIssuesTable,CleaningReport,ResultsTabs}.tsx`
- Modify: `frontend/src/pages/RunPage.tsx`, `frontend/src/pages/DashboardPage.tsx`, `e2e/tests/phase1.spec.ts` → rename to `e2e/tests/flow.spec.ts`
- Test: `frontend/src/components/results/{QualityGauge,CleaningReport}.test.tsx`

**Interfaces:**
- Consumes: `getRunResults` payloads from Tasks 2–3.
- Produces:
  - `ResultsTabs` with tabs Overview | Data Quality | Cleaning Report (accessible tablist; selected tab kept in URL `?tab=`).
  - Overview: `QualityGauge` (Recharts radial gauge 0–100 for `after.overall`, with "▲ +N.N from before" delta chip coloured success/danger), stat tiles: rows before→after, columns before→after, duplicates removed, values imputed, outliers flagged.
  - Data Quality: `QualityDimensions` — horizontal grouped bars before vs after per dimension (before = muted, after = primary), and `QualityIssuesTable` (column, issue, count, %, severity badge low=neutral/medium=warning/high=danger), sorted by severity then pct.
  - Cleaning Report: summary chips per action + table of actions (action label, column, rows affected, detail); dropped and added columns listed.
  - `DashboardPage`: if the user has a finished run, show its Overview with a link to the full run; else existing empty state.
  - Theme tokens only; charts use primary/muted/success/warning/danger tokens via a small `chartColors` helper reading CSS variables or Tailwind config — no raw hex in components.
- [ ] **Step 1: Write failing tests:** gauge shows rounded score and delta sign/colour; CleaningReport lists actions with readable labels (e.g. `impute_median` → "Filled missing values (median)") and dropped columns.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** vitest + tsc → PASS. Update E2E (renamed file): after roles review → Continue → checklist (Data quality checked) → Run analysis → wait for status done (≤ 60 s) → Overview shows a quality score → Data Quality tab shows dimension chart → Cleaning Report shows ≥ 1 action → sidebar Recent Runs lists the run → then the existing delete/logout steps. Run with stack rebuilt: `cd e2e && PW_CHANNEL=chrome npx playwright test` → PASS.
- [ ] **Step 5:** Commit `feat: results tabs for data quality and cleaning report`.
