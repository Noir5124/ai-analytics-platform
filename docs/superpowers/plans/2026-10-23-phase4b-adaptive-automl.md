# Phase 4b — Adaptive AutoML Engine, Trust & Business-first Predictions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Predictions that hold up on any uploaded dataset: validation chosen per dataset, light tuning, CatBoost and (GPU) TabICL candidates, honest tie handling, conformal ranges, auto-selected forecasting, counterfactual what-if suggestions, a business-first UI, and an offline evaluation suite for the FYP report.

**Architecture:** Extends `backend/app/models/` (new `validation.py`, `tuning.py`, `conformal.py`, `foundation.py`, `counterfactual.py`; `train.py` orchestrates), replaces the Holt-Winters core of `models/forecast.py` with StatsForecast auto-selection, adds a counterfactual endpoint in `app/simulate/`, an optional GPU backend image (`backend/Dockerfile.gpu`, compose profile `gpu`), a redesigned Predictions/What-if UI, and an offline `evaluation/` suite (not shipped in the app image).

**Tech Stack:** scikit-learn, **catboost**, **statsforecast**, optional **torch (CUDA) + tabicl** (GPU profile only), React/Recharts. Offline only: autogluon, tabpfn (v2), RealMLP implementation (pytabkit), openml.

**Spec:** `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md` §6.6–§6.7 + CLAUDE.md "Predictive" and "Model set & fit diagnostics" rules (which this plan extends). Research basis: user-approved comparison (TabArena 2025, TabICL ICML 2025, TabPFN v2 Nature 2025, AMLB/ICLR 2025 AutoML benchmarks); local evidence `.superpowers/model-benchmark.md`.

## Global Constraints

- All existing honesty rules stay: held-out metrics only, baseline always shown, leakage guard, never train on imputed targets, weak/suspicious/fit flags, JSON-safe aggregate payloads, owner-scoped endpoints, encrypted model files.
- **Validation selection (per dataset, deterministic):**
  - `time` — when a time axis column exists (`pick_time_column`): rows sorted by time; CV = `TimeSeriesSplit(n_splits=5)` (expanding window); holdout = latest 20% of rows.
  - `group` — else when an id-typed column with an entity role (`customer_id, employee_id, patient_id, product_id, account_id, driver_id, vehicle_id, doctor_id`) repeats (distinct count < 50% of rows): `GroupKFold(5)` (classification: `StratifiedGroupKFold(5, shuffle, seed 42)`); holdout = `GroupShuffleSplit(test_size=0.2)`.
  - else `stratified` (classification: `StratifiedKFold(5, shuffle, 42)`) / `kfold` (regression: `KFold(5, shuffle, 42)`); holdout = random 20% (stratified for classification).
  - Payload `validation: {kind, column?, reason}` (human reason e.g. "Rows are ordered by order_date, so models are tested on later periods than they learn from"). Learning curve, conformal calibration and tuning use the same splitter family.
- **Candidates:** baseline, linear, bounded RF, regularised HistGB (unchanged settings), **CatBoost** (`iterations=500, learning_rate=0.05, depth=6, l2_leaf_reg=3, od_type="Iter", od_wait=50` via internal eval split, `thread_count=1`, `random_seed=42`, `verbose=False`; categorical columns passed natively; class weights `Balanced` when imbalanced; log1p wrapper rules as RF/HGB), **TabICL** (classification only unless the installed version supports regression — verify; only when `torch.cuda.is_available()` and rows_used ≤ 20,000 and features ≤ 500; otherwise listed as `skipped` with reason "GPU not available" / "Dataset too large for the GPU model").
- **Light tuning:** for HistGB and CatBoost only, inside each outer training fold, `HalvingRandomSearchCV(n_candidates=8, factor=3, cv=3, random_state=42)` on ≤ 5,000 rows of that fold, over small fixed spaces (HGB: learning_rate {0.03,0.06,0.1}, max_leaf_nodes {7,15,31}, min_samples_leaf {10,20,40}, l2 {0,1,5}; CatBoost: depth {4,6,8}, learning_rate {0.03,0.05,0.1}, l2_leaf_reg {1,3,10}). Skipped (defaults used, `tuned: false`, reason) when rows_used > 20,000 or the stage's elapsed time exceeds 60 s. Tuning never sees the outer evaluation fold.
- **Tie rule:** after ranking, every non-baseline model whose primary-metric mean is within max(best_std, 0.01) (R²/F1) — or within 3% relative MAE for skewed targets — of the best is `tied: true`. Among tied models the **recommended** model is the simplest by order `linear < random_forest < gradient_boosting < catboost < tabicl`. Payload `best_model` = recommended; `tied_with: [...]`. UI shows "Tied" chips and the note "These models perform the same on unseen data; we recommend the simplest because it's easier to explain and more stable."
- **Conformal ranges (no new dependency):** regression — cross-conformal: out-of-fold absolute residuals of the recommended model from the validation splitter; q = the ⌈(n+1)(1−α)⌉/n empirical quantile, α = 0.10; for log-target models compute residuals in log space and transform the interval back (asymmetric); report `interval: {level: 0.9, half_width or lower/upper offsets, empirical_coverage_holdout}`. Classification — prediction sets via out-of-fold probability scores (score = 1 − p(true class)); report `set_threshold` and holdout coverage and average set size. Simulate/what-if outputs carry the interval/set.
- **Forecast:** StatsForecast `AutoETS`, `AutoARIMA`, `AutoTheta` (season length from granularity: week 52, month 12, quarter 4; seasonal only with ≥ 2 full seasons) fitted on history minus holdout; pick the lowest holdout MAE; refit on full history; 80/95% intervals from the chosen model's `level=[80, 95]`; payload adds `model_selected` and `candidates: [{model, holdout_mae}]`. Existing rules (≥ 12 complete periods, partial last period excluded, non-negative clip, unknown metric → unavailable) unchanged. Flat/constant history → unavailable "History is flat — nothing to forecast".
- **Counterfactuals:** `POST /api/runs/{id}/whatif/counterfactual` body `{inputs, goal}` (classification `{target_class}`; regression signed `{change_pct}`, e.g. 10 or -10, non-zero, |change_pct| <= 1000; already-met class goals return `already_achieved: true` with no suggestions; a zero current estimate is 400 `goal_needs_nonzero_base`); search only over the ≤ 6 drivers within observed [min, max] (numeric grid of 21 points; categorical: all listed categories), changing at most 2 drivers, minimising normalised change (|Δ| / (p95 − p5); categorical change = 1); return up to 3 suggestions, best first by (number of changes, distance) and each changing a different set of drivers, `{changes: [{driver, from, to}], output (with interval/set)}`; ≤ 300 model evaluations per request, < 1 s warm. Response always includes `note: "Suggestions show associations in your data, not proven causes."` Formula mode → 400 `counterfactual_unavailable`.
- **GPU profile:** `backend/Dockerfile.gpu` (PyTorch CUDA runtime base, same app code, extra deps torch + tabicl), compose service `backend-gpu` under profile `gpu` with `deploy.resources.reservations.devices` (nvidia, count 1), same env/volumes/ports as `backend` (only one of them runs). Default `docker compose up` unchanged (no torch). Results payload `engine: {gpu: bool, device: str|null}`; UI note "Deep-learning model skipped — no GPU available" when skipped.
- **Performance:** CPU 50k×60 prediction stage ≤ 150 s (tuning skipped > 20k rows); ≤ 20k rows with tuning ≤ 120 s; counterfactual < 1 s warm.
- **Privacy:** no raw rows in payloads beyond the existing flagged ≤ 500 points; counterfactual responses contain only driver values the user set or grid values within observed ranges.
- **Licences:** record each new dependency's licence in `docs/third-party-licences.md`; TabPFN used **offline only** in the evaluation suite.
- Theme tokens only in the frontend.

## Review Focus

1. **Time-ordered data** evaluated with shuffled folds would overstate accuracy → time-based validation chosen automatically; test with a sorted-by-date dataset whose target trends over time: time-CV score < shuffled-CV score and `validation.kind == "time"`. (Task 1)
2. **Repeated customers** across folds → grouped validation; test with a customer-level effect. (Task 1)
3. **Tuning leaking into evaluation** → tuning only inside outer training folds; test by asserting the search never receives evaluation-fold indices (spy). (Task 1)
4. **Conformal coverage** must actually hold on the holdout (≈ 90% ± tolerance) for regression and classification, including log-target models. (Task 2)
5. **No GPU / no torch installed** → the app works unchanged with TabICL listed as skipped. (Task 3)

---

### Task 1: Adaptive validation, light tuning, CatBoost, tie rule

**Files:** Create `backend/app/models/{validation,tuning}.py`; Modify `backend/app/models/{train,prediction_stage}.py`, `backend/pyproject.toml` (catboost); Test `backend/tests/models/test_{validation,tuning,catboost,ties}.py`

**Interfaces:**
- `choose_validation(df, columns, task, y) -> Validation(kind, splitter, holdout_split(X,y) -> (train_idx, test_idx), column, reason)`.
- `tune(estimator_pipeline, X, y, task, splitter_kind) -> (best_params | None, info)`; used inside a custom estimator wrapper so `cross_validate` refits the search per outer fold.
- `train_and_select(...)` returns, in addition to existing keys: `validation`, `tuned: {model: bool}`, leaderboard entries with `tied`, `best_model` (recommended), `tied_with`.
- [ ] Tests (Review Focus 1–3) + CatBoost appears in the leaderboard with finite metrics on samples; tie rule picks linear in a three-way tie (reproduce the user's 0.85/0.85/0.85 case synthetically); existing model tests stay green.
- [ ] Implement; full suite; perf check 20k×60 (tuning) and 50k×60 (no tuning) — record timings in the report; commit `feat: adaptive validation, light tuning, CatBoost, tie rule`.

### Task 2: Conformal ranges

**Files:** Create `backend/app/models/conformal.py`; Modify `train.py`, `prediction_stage.py`, `backend/app/simulate/{model_whatif,service}.py` (simulate outputs carry interval/set); Test `backend/tests/models/test_conformal.py`, `backend/tests/simulate/test_simulate_api.py` additions.
- [ ] Tests: coverage on synthetic regression (normal noise) within [0.86, 0.94] on holdout; log-target asymmetric interval covers ≈ 0.9; classification set coverage ≈ 0.9 and average set size reported; simulate output includes the interval; JSON-safe. Implement; commit `feat: conformal prediction ranges`.

### Task 3: GPU profile + TabICL candidate

**Files:** Create `backend/Dockerfile.gpu`, `backend/app/models/foundation.py`, `docs/third-party-licences.md`; Modify `docker-compose.yml`, `train.py` (candidate registration), `prediction_stage.py` (engine info); Test `backend/tests/models/test_foundation.py` (CPU-only tests: skip reason when no CUDA; adapter contract tested with a fake estimator).
- [ ] Verify TabICL's current API, licence and regression support (record in the licences doc and the report). Build the GPU image; on the user's GTX 1650 run TabICL on `samples/delivery_logistics.csv` (classification target) and the supply-chain test file (late_delivery), record accuracy and time vs other candidates. Default CPU stack must still build and pass all tests without torch. Commit `feat: optional GPU profile with TabICL candidate`.

### Task 4: Auto-selected forecasting

**Files:** Modify `backend/app/models/forecast.py`, `backend/pyproject.toml` (statsforecast); Test `backend/tests/models/test_forecast.py` updates.
- [ ] Tests: seasonal synthetic series → a seasonal model selected and holdout MAE lower than a non-seasonal fit; trend series → selected model reported; flat series → unavailable; intervals ordered; existing forecast tests updated for the new payload fields. Implement; commit `feat: auto-selected forecasting (ETS/ARIMA/Theta)`.

### Task 5: Counterfactual suggestions

**Files:** Create `backend/app/simulate/counterfactual.py`; Modify `backend/app/simulate/{router,schemas,service}.py`; Test `backend/tests/simulate/test_counterfactual.py`.
- [ ] Tests: classification flip found with ≤ 2 changes on a synthetic separable model; regression +10% goal; respects observed bounds; ≤ 300 evaluations (spy); owner-scoped 404; formula mode → 400; note always present; < 1 s warm. Implement; commit `feat: counterfactual what-if suggestions`.

### Task 6: Business-first Predictions & What-if UI

**Files:** Modify `frontend/src/components/results/{PredictionsTab,ModelLeaderboard}.tsx`, `frontend/src/components/whatif/*`, `frontend/src/lib/{predictions,whatif}.ts`; Create `frontend/src/components/results/{AnswerCard,DriverSentences,HowWeKnow}.tsx`, `frontend/src/components/whatif/{GuidedQuestions,SuggestionCards}.tsx`; Tests alongside.
- Predictions: **AnswerCard** first — "Can we predict <target>?" ✅/⚠️/❌ with one sentence (e.g. "Yes — typically within ±33, and 9 in 10 predictions fall within ±61 (90% range)"), reliability dots derived from fit/weak/unstable/tie flags, validation sentence; **DriverSentences** ("Distance is the biggest factor (62%) — longer distances mean higher shipping cost") using importance + sign of partial dependence if available (else neutral wording); **HowWeKnow** collapsible containing the existing leaderboard (with Tied chips, training score, fit badges, tuned marker, skipped TabICL row with reason), learning curve, predicted-vs-actual / confusion, excluded inputs; engine note (GPU/CPU).
- What-if: **GuidedQuestions** ("What if <top driver> changes by…", preset ±10/±25%) plus the existing sliders under "Fine-tune inputs"; outcome shows the conformal range/set; **SuggestionCards** "How could we reach <goal>?" calling the counterfactual endpoint, each card listing ≤ 2 changes and the resulting estimate, with the association note.
- [ ] Tests for answer variants (good/weak/tied/unstable), driver sentences, guided presets, suggestions rendering; vitest + tsc; E2E updated; screenshots (throwaway account; supply-chain test file; targets `shipping_cost` and `late_delivery`; CPU stack) → `.superpowers/p4b2-predictions-*.png`, `.superpowers/p4b2-whatif.png`. Commit `feat: business-first predictions and guided what-if`.

### Task 7: Offline evaluation suite (for the FYP report)

**Files:** Create `evaluation/{README.md,datasets.py,run_app_pipeline.py,run_references.py,report.py}`, `docs/evaluation/results.md` (generated tables); not imported by the app; separate requirements file `evaluation/requirements.txt` (openml, autogluon.tabular, tabpfn (v2), pytabkit).
- ~12 OpenML datasets: mix of regression/classification, 1k–50k rows, categorical-heavy and numeric, at least 3 with a time column and 2 with repeated entities (document choice + IDs). Run the app's own pipeline (profile → clean → build_dataset → train_and_select) and references (AutoGluon `medium_quality` 10-min budget, TabPFN v2 where ≤ 10k rows on GPU, RealMLP default) under the same validation splits; report primary metric ± std, time, and rank; plus conformal coverage per dataset.
- [ ] Run inside a throwaway container (GPU profile image for TabPFN/TabICL); write `docs/evaluation/results.md` with tables + a short honest discussion; commit `docs: evaluation suite and results`.

### Task 8: Docs

**Files:** Modify `CLAUDE.md` (Predictive/Model-set rules updated for validation kinds, tuning, CatBoost/TabICL, tie rule, conformal, auto-forecast, counterfactuals, GPU profile command), `README.md` (GPU instructions).
- [ ] Commit `docs: phase 4b status and rules`.
