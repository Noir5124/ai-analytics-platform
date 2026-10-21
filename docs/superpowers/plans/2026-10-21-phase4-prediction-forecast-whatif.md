# Phase 4 — Predictive Analytics, Forecasting & What-if Simulator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Users can pick a target column and get an honestly evaluated predictive model (leaderboard, metrics, drivers), forecast a KPI forward with uncertainty bands, and explore "what if" scenarios by moving the top drivers (or KPI inputs when no model exists), saving and comparing scenarios.

**Architecture:** New backend package `app/models/` (target suggestions, feature building + leakage guard, supervised training, forecasting, stages, persistence) and `app/simulate/` (model-based and formula-based what-if, scenarios API). Runs accept per-feature `options`. Trained models are stored encrypted (joblib bytes via `store_encrypted`) with metadata in `trained_models`. Frontend adds run options on the Analyze page, a Predictions tab (models + forecast) and a What-if tab.

**Tech Stack:** scikit-learn (Pipelines, ColumnTransformer, CV, permutation importance), statsmodels (ExponentialSmoothing), joblib; Recharts on the frontend.

**Spec:** `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md` §4 (`trained_models`, `whatif_scenarios`), §6.6, §6.7, §8.3. Obey `CLAUDE.md` (core principles + Established rules).

## Global Constraints

- **Honesty:** every metric is computed on held-out data (cross-validation), never on training data. Results always show the baseline next to the best model. `weak_model: true` when best − baseline < 0.05 on the primary metric (R² for regression, macro-F1 for classification); UI then says "This model barely beats a simple guess — don't rely on it". Predictions are labelled as estimates with their error.
- **Never train on imputed targets:** rows whose target was missing before cleaning (use `<target>_was_missing` where present; otherwise recompute from the raw frame) are dropped. Rows with missing target are dropped. Report `rows_used`.
- **Leakage guard:** excluded from features: the target; id/text/excluded columns; cleaning-added columns (`*_was_missing`, `is_outlier_*`); raw datetime columns (replaced by `<col>_month` and `<col>_dayofweek` from the time-axis column only); any feature with |Pearson r| ≥ 0.98 with a numeric target; any single feature whose own 3-fold CV primary score ≥ 0.98 (classification accuracy / regression R²). Excluded features are listed with reason (`"identifier"`, `"possible leakage"`, …).
- **Task type:** boolean or categorical target → classification (2–20 classes, else rejected with reason "too many classes"); numeric → regression. Minimum 100 usable rows (`MIN_ROWS`), and for classification every class needs ≥ 10 rows (rarer classes → rejected with reason).
- **Candidates (fixed):** baseline (`DummyRegressor(strategy="mean")` / `DummyClassifier(strategy="most_frequent")`), linear (`Ridge(alpha=1.0)` / `LogisticRegression(max_iter=1000)`), `RandomForest*(n_estimators=200, random_state=42, n_jobs=1)`, `HistGradientBoosting*(random_state=42)`. Preprocessing: numeric → median impute (+ StandardScaler for linear); categorical → most-frequent impute + OneHotEncoder(handle_unknown="ignore", max_categories=20). 5-fold CV: `KFold(5, shuffle=True, random_state=42)` / `StratifiedKFold(...)`. Training sample cap 50,000 rows (random, seed 42; reported).
- **Metrics:** regression R², MAE, RMSE (mean ± std over folds); classification accuracy, macro-F1, ROC-AUC (binary only; multiclass omitted). Best = highest mean primary metric. Feature importance = permutation importance (n_repeats=5, seed 42) of the refit best model on a 20% holdout, aggregated to original columns, top 10, as share of total importance.
- **Forecast:** metric = a KPI id with `status ok` and a time series, or an additive measure column; uses the KPI time axis and granularity; the partial last period is excluded from fitting; needs ≥ 12 complete periods (else unavailable "Needs at least 12 periods of history"); seasonal component only with ≥ 2 full seasons (12 months / 4 quarters / 52 weeks per season); model `ExponentialSmoothing(trend="add", damped_trend=True, seasonal="add"|None)`; horizon option 1–12 (default 3); holdout = last min(horizon, 20% of periods) periods → MAE and MAPE (MAPE omitted when any actual is 0); 80% and 95% intervals from 1,000 simulated paths (seed 42). Negative bounds clipped at 0 for non-negative roles.
- **What-if:** model-based uses the run's best model; drivers = top ≤ 6 input features by importance; numeric sliders bounded to observed [min, max] of training data (no extrapolation possible), step = range/100; categorical selects list training categories (top 20); baseline = medians/modes. Warning `near_edge` when a value is in the outer 5% (below p5 or above p95). Output: prediction (regression value with ± CV RMSE, or class probabilities), delta vs baseline. Formula-based fallback (no prediction run): sliders −50%..+50% (step 5%) on columns holding additive roles used by available KPIs; KPIs recomputed with `compute_kpis` on the scaled cleaned frame; output = KPI values + deltas. Scenarios: name ≤ 60 chars, ≤ 20 per run, compare ≤ 4.
- **Privacy:** payloads aggregates only; predicted-vs-actual scatter ≤ 500 sampled holdout points flagged `contains_points`; confusion matrix counts only; no raw rows.
- **Security:** model files encrypted at rest and loaded only from the run's own `model_path` after ownership check; scenario and simulate endpoints owner-scoped (404 for others).
- **Performance:** a prediction stage on 50k × 60 completes < 120 s with RUN_WORKERS=2 (RF n_estimators fixed; HistGB fast); simulate endpoint responds < 500 ms (model cached per run in an LRU of 8 models).
- Feature availability: `prediction` requires `min_rows_for_ml` + `target`; `forecast` requires `has_time_axis` + `min_rows_for_ml`; `whatif` requires `prediction` selected in the same run OR `kpis` selected (formula mode). Theme tokens only in frontend.

## Review Focus

1. **Target that leaks** (predict `late_flag` from `delivery_time` + `promised_time`; predict `revenue` with `unit_price`×`quantity` present) → leaked features excluded or the model flagged; never a "99% accurate" headline from leakage. → Task 2 test `test_leaky_feature_excluded`.
2. **Imputed target rows** never used for training. → Task 2 test `test_imputed_target_rows_dropped`.
3. **Too little history for forecast** → clear unavailable reason, no fabricated forecast line. → Task 3 test `test_forecast_needs_12_periods`.
4. **What-if inputs outside observed range** (API called directly with extreme values) → rejected 400 `out_of_range` with bounds; UI cannot produce them. → Task 4 test `test_simulate_rejects_out_of_range`.
5. **Run deleted / other user** → simulate and scenarios endpoints 404; model file removed with dataset/run deletion. → Task 4 tests.

---

### Task 1: Run options, target suggestions, model/scenario tables

**Files:** Create `backend/app/models/{__init__,targets,records}.py`, `backend/alembic/versions/0005_models_scenarios.py`; Modify `backend/app/runs/{schemas,service,router,features}.py`, `backend/app/datasets/{router,service}.py` (targets endpoint; delete also removes model files); Test `backend/tests/models/test_targets.py`, `backend/tests/runs/test_run_options.py`

**Interfaces:**
- `RunCreate.options: dict = {}` validated: `options.prediction.target: str` (required when `prediction` selected; must be a column in effective columns and a valid target), `options.forecast.metric: str` (KPI id or column; optional → default chosen by stage), `options.forecast.horizon: int` 1–12 (default 3). Errors 400 `invalid_option` with details. Stored on `analysis_runs.options` JSONB (migration).
- `suggest_targets(columns: dict) -> list[dict]` → `[{column, task: "regression"|"classification", role, reason}]` ranked: KPI-relevant roles first (`revenue, profit, delivery_time, late_flag, churn_flag, attrition_flag, stockout_flag, return_flag, readmitted_flag, satisfaction, rating, length_of_stay, conversions, quantity, cost`), then other numeric measures, then booleans/categoricals with 2–20 classes; excludes ids/text/excluded/datetime. `GET /api/datasets/{id}/targets` (owner-scoped).
- Models: `TrainedModel(id, run_id FK CASCADE, kind "supervised"|"forecast", target, algorithm, metrics JSONB, feature_schema JSONB, model_path nullable, created_at)`; `WhatIfScenario(id, run_id FK CASCADE, name, inputs JSONB, outputs JSONB, created_at)`. `records.py`: `save_model(db, run_id, ...)`, `get_run_model(db, run_id, kind)`.
- Dataset/run deletion removes model files (same transaction pattern as cleaned files: collect paths via `DELETE … RETURNING`).
- [ ] Tests: suggestions ranking on samples; options validation (missing target → 400, unknown column, horizon 0/13 → 400); model file removed on dataset delete; migration upgrade/downgrade/check. Implement; full suite; commit `feat: run options, target suggestions, model and scenario tables`.

### Task 2: Supervised prediction stage

**Files:** Create `backend/app/models/{features,leakage,train,prediction_stage,store}.py`; Modify `backend/app/pipeline/__init__.py` (register `("prediction", prediction_stage, "Prediction", "prediction")`), `backend/app/runs/features.py` (`prediction` available), `backend/pyproject.toml` (scikit-learn, statsmodels, joblib); Test `backend/tests/models/test_{features,leakage,train,prediction_stage}.py`

**Interfaces:**
- `build_dataset(df, columns, target, time_column) -> (X: DataFrame, y: Series, task, excluded: list[{column, reason}], rows_used, rows_dropped_imputed)` per Global Constraints.
- `leakage_exclusions(X, y, task) -> list[{column, reason: "possible leakage", score}]`.
- `train_and_select(X, y, task) -> dict` → `{task, primary_metric, leaderboard: [{model, metrics: {name: {mean, std}}}], best_model, baseline_model, weak_model, importance: [{feature, share}], holdout_points? (≤500, regression), confusion_matrix? {labels, counts} (classification), classes?, sample_capped, rows_used}` plus the fitted best pipeline (not in payload).
- `prediction_stage(df, ctx)`: reads `options.prediction.target` from ctx (add `options: dict` to `StageContext`, executor fills it from the run); payload = `train_and_select` dict (JSON-safe) + `excluded_features` + `charts` (ChartSpecs via existing chart engine: importance hbar; predicted-vs-actual scatter or confusion-matrix heatmap; leaderboard as data, not chart) + `feature_schema` (inputs: numeric `{name, min, max, p5, p95, median}`, categorical `{name, categories (top 20), mode}`); persists the best pipeline encrypted via `store.save_pipeline(run_id, pipeline) -> path` and a `TrainedModel` row (executor provides a session factory or the stage returns `artifacts` for the executor to persist — pick one, keep the executor generic: **ruling — stages may return `StageResult.artifacts: dict[str, bytes]`; executor stores them encrypted and records `TrainedModel` rows from `payload["model_record"]`**).
- [ ] Tests: `test_regression_on_sales_sample` (target revenue: leaderboard has 4 models, metrics finite, baseline R² ≈ 0 ± 0.05); `test_classification_on_logistics_sample` (late_flag); `test_leaky_feature_excluded` (synthetic: target = a*x exactly → x excluded "possible leakage"); `test_imputed_target_rows_dropped`; `test_too_many_classes_rejected`; `test_rare_class_rejected`; `test_weak_model_flag` (pure noise target → weak_model true); `test_payload_privacy_and_json_safety`; `test_model_artifact_persisted_and_loadable` (decrypt → joblib.load → predict on one baseline row); `test_prediction_performance` (50k × 30 synthetic < 120 s, mark slow if needed). Implement; full suite; commit `feat: supervised prediction stage with leakage guard and honest CV`.

### Task 3: Forecast stage

**Files:** Create `backend/app/models/forecast.py`; Modify pipeline registration (`("forecast", forecast_stage, "Forecast", "forecast")`), `features.py` (`forecast` available); Test `backend/tests/models/test_forecast.py`

**Interfaces:**
- `forecast_series(periods: list[{label, value}], granularity, horizon, non_negative: bool) -> dict` → `{history: [{label, value}], forecast: [{label, value, lo80, hi80, lo95, hi95}], seasonal: bool, holdout: {periods, mae, mape?}, model: "holt_winters_damped"}`; raises `ForecastError(reason)`.
- `forecast_stage(df, ctx)`: metric from `options.forecast.metric`, default = first available additive KPI with a series (else first additive measure column aggregated by period with ADDITIVE rule); reuses KPI time axis (`resolve_time_axis`, `period_series`); payload `{metric, metric_label, unit, granularity, ...forecast_series, chart: ChartSpec (line history + forecast + bands as annotations/series)}` or `{status: "unavailable", reason}`.
- [ ] Tests: `test_forecast_needs_12_periods`; `test_seasonal_only_with_two_seasons`; `test_intervals_ordered` (lo95 ≤ lo80 ≤ value ≤ hi80 ≤ hi95); `test_non_negative_clip`; `test_partial_last_period_excluded`; `test_holdout_metrics_computed`; `test_forecast_on_supply_chain_fixture`. Implement; full suite; commit `feat: forecasting stage with intervals and holdout error`.

### Task 4: What-if simulator backend

**Files:** Create `backend/app/simulate/{__init__,model_whatif,formula_whatif,scenarios,schemas,router,cache}.py`; Modify pipeline registration (`("whatif", whatif_stage, "What-if setup", "whatif")` — stage only builds the config payload), `features.py` (`whatif` available with its rule), `backend/app/main.py`; Test `backend/tests/simulate/test_*.py`

**Interfaces:**
- `whatif_stage(df, ctx)` → payload `{mode: "model"|"formula", drivers: [{name, kind: "numeric"|"categorical", min?, max?, step?, p5?, p95?, baseline, categories?}], baseline_output, target?, task?, error_band?}`; formula mode drivers = additive KPI input columns with `{name, kind: "percent", min: -50, max: 50, step: 5, baseline: 0}`.
- Endpoints (owner-scoped, run must be `done`/`partial` with a whatif result): `POST /api/runs/{id}/whatif/simulate` body `{inputs: {driver: value}}` → `{output, baseline_output, delta, warnings: [{driver, kind: "near_edge"}]}`; 400 `out_of_range` / `unknown_driver`. `GET/POST /api/runs/{id}/whatif/scenarios`, `DELETE /api/runs/{id}/whatif/scenarios/{sid}` (≤ 20 per run → 400 `too_many_scenarios`).
- `cache.py`: LRU(8) of decrypted pipelines keyed by run id (thread-safe).
- Model mode: non-driver features fixed at baseline; regression output `{value, error_band: cv_rmse}`; classification `{probabilities: {class: p}, predicted_class}`. Formula mode: scale chosen columns by (1 + pct/100) on the cleaned frame, `compute_kpis`, output `{kpis: [{id, label, value, unit, baseline_value, delta}]}` only for KPIs that use a moved column.
- [ ] Tests: model mode regression + classification outputs; `test_simulate_rejects_out_of_range`; near_edge warning; formula mode cost +10% → total cost KPI +10% exactly; scenarios CRUD + limit; ownership 404s; cache hit path; performance (< 500 ms after warm cache). Implement; full suite; commit `feat: what-if simulator API (model and formula modes) and scenarios`.

### Task 5: Frontend — run options and Predictions tab

**Files:** Create `frontend/src/components/runs/{TargetPicker,ForecastOptions}.tsx`, `frontend/src/components/results/{PredictionsTab,ModelLeaderboard,ForecastChart}.tsx`, `frontend/src/lib/predictions.ts`; Modify `AnalyzePage.tsx`, `FeatureChecklist.tsx` (options appear under their feature when checked), `ResultsTabs.tsx`, `lib/runs.ts`; Tests alongside.

**Interfaces:**
- AnalyzePage: when `prediction` checked → `TargetPicker` (suggestions from `/targets`, grouped "Recommended" / "Other", shows task type "Predict a number" / "Predict a category"); when `forecast` checked → metric select (KPIs with series + additive measures) and horizon (1–12, default 3, label by granularity e.g. "3 months"); `whatif` hint text "Uses the prediction model, or KPI inputs if no model". Run disabled until required options set.
- Predictions tab (shown when prediction or forecast ran): Model card — headline "Best model: Gradient boosting · R² 0.62 (± 0.03) vs simple guess 0.00" in plain language with metric explanations (tooltips: "R² — share of variation explained", "MAE — typical error", …); weak_model danger banner; leaderboard table (baseline row muted); drivers lollipop/hbar ("What drives <target>"); predicted-vs-actual scatter with y=x line or confusion-matrix heatmap; "Not used" list of excluded features with reasons; sample-cap note. Forecast card — `ForecastChart` line history (solid) + forecast (dashed) + 80%/95% bands (shaded, theme tokens), holdout error ("Typical error on recent periods: …"), seasonal note; unavailable → reason. Deterministic insight lines (reuse `lib/insights.ts` style).
- [ ] Tests: TargetPicker grouping/selection; options required gating; PredictionsTab weak banner, leaderboard ordering, excluded list; ForecastChart band rendering and unavailable state. vitest + tsc pass; commit `feat: prediction options and predictions tab`.

### Task 6: Frontend — What-if tab, scenarios, E2E, docs

**Files:** Create `frontend/src/components/whatif/{WhatIfTab,DriverControl,OutcomePanel,ScenarioList,ScenarioCompare}.tsx`, `frontend/src/lib/whatif.ts`; Modify `ResultsTabs.tsx`, `e2e/tests/flow.spec.ts`, `CLAUDE.md`, `README.md`.

**Interfaces:**
- What-if tab: left — driver controls (slider with min/max labels and the p5–p95 "typical range" band marked; select for categorical; percent slider in formula mode), "Reset to baseline"; right — outcome panel: big predicted value (or class probabilities bar / KPI list in formula mode), delta vs baseline coloured by direction where known, error band text ("± 1,240 typical error"), near-edge warnings; debounce 250 ms; "Save scenario" (name) → list; select up to 4 → compare table (inputs and outputs side by side). Clear disclaimer: "Estimates from a model trained on your data — not guarantees".
- E2E: run `samples/sales_retail.csv` with prediction (target revenue) + forecast + whatif → Predictions tab shows leaderboard and forecast chart; What-if: move one slider → outcome changes; save a scenario → listed.
- Screenshots (throwaway account; supply-chain test file, niches Supply Chain + Sales/Retail, prediction target e.g. `late_delivery` or `revenue`, forecast default, whatif): Predictions tab and What-if tab → `.superpowers/p4-predictions.png`, `.superpowers/p4-whatif.png`.
- Docs: CLAUDE.md status → Phase 4 complete, next Phase 5; Established rules gain the Phase 4 rules (leakage guard, never train on imputed targets, weak_model, forecast ≥12 periods, what-if bounded to observed range); README features.
- [ ] Tests (DriverControl bounds/step, near-edge warning display, scenario compare ≤ 4, formula mode); vitest + tsc + E2E pass; commit `feat: what-if simulator UI with scenarios` and `docs: phase 4 status`.
