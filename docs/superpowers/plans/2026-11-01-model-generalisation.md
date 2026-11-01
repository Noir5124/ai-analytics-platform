# Model Generalisation and Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure the prediction engine on about 15 real public datasets, then fine-tune it for general data, keeping only the changes that the measurements support, and prove that the stated drivers and KPI insights are right on data with a known answer.

**Architecture:** A new top-level `evaluation/` package (never imported by `backend/app`, never in the app image) runs the app's own `prediction_stage` on each dataset, then scores the returned model on an outer 20% split that the app never saw. Every change to `backend/app/models/*` is an experiment: run the harness, compare with the last accepted run, keep or revert by fixed rules. Insight accuracy is tested with seeded synthetic data whose true drivers, directions and leak columns are known.

**Tech Stack:** Python 3.12, pandas, scikit-learn, CatBoost (all already in the backend image); extra, harness-only: LightGBM, optional AutoGluon (separate requirements files, separate throwaway image).

**Spec:** none (this plan's "Goals and decisions" section is the spec). Source of truth for established rules: `D:\FYPP\CLAUDE.md` (Predictive, Validation, Model set & fit diagnostics, Tuning, Tie rule, Ranges, Forecast, What-if). Background: `.superpowers/model-benchmark.md` (earlier spike: bounded RF good, default HGB overfits, macro-F1 at 0.5 hides signal on imbalanced targets, R2 unstable on heavy tails) and the deferred "Task 7: Offline evaluation suite" in `docs/superpowers/plans/2026-10-23-phase4b-adaptive-automl.md` (this plan replaces it; the GPU/TabICL/TabPFN references stay deferred).

---

## Goals and decisions

**User goal (binding):** "fine tune my models for generalised datasets so that they can provide better and more accurate insights and test it on multiple actual datasets to ensure it is performing accurately."

Decisions (already made, do not reopen):

1. **Tests use public business-niche datasets plus standard ML benchmarks** and produce a results table for the FYP report (`docs/evaluation/results.md`).
2. **Harness first.** Nothing in `backend/app/models` changes until a baseline run is committed (Task 4).
3. **What is measured, per dataset:** primary metric (R2 or macro-F1, or MAE for skewed targets, as the app decides) as 5-fold CV mean ± std; the simple-guess baseline; gain over the baseline; chosen model (`best_model`, `best_scoring_model`, `tied_with`); wall time; `weak_model` / `suspiciously_good` flags; validation kind; conformal holdout coverage and width; leakage exclusions with reasons; and an independent **outer score** (below).
4. **Outer holdout (guards against tuning to the harness).** The harness splits each dataset 80/20 with its own seed (2024) and, for datasets with a time column, by time (latest 20%) and for datasets with a repeated entity, by entity. The app pipeline sees only the 80%; the returned model is scored on the 20% together with conformal coverage on that 20%. The app's CV uses its fixed seed 42, so CV-only decisions would overfit those folds; the outer score is the primary decision signal.
5. **Acceptance rule for an experiment** (`evaluation/compare.py` implements it; the task never overrides it by hand). Per dataset `gain` = (regression, non-skewed) R2 − baseline R2; (regression, skewed target) 1 − MAE/baseline MAE; (classification) macro-F1 − baseline macro-F1. Noise: CV gain `max(std_before, std_after, 0.01)`, outer gain `0.02`. A change is **accepted** only if all hold: (a) median Δgain on the outer score ≥ 0 and median Δgain on CV ≥ 0; (b) datasets improved beyond noise > datasets worsened beyond noise (outer score); (c) no dataset worsens on the outer score by more than `max(noise, 0.03)`, unless it is listed with a reason in `docs/evaluation/experiments.md`; (d) honesty invariants: outer conformal coverage within `[0.85, 0.95]` and not lower than before by more than 0.03, no dataset newly flips from `weak_model=true` to `false` unless its outer gain is above noise, no new `suspiciously_good` leak that was not there, no run errors; (e) total time ≤ 1.25× the accepted run and every dataset ≤ 1.5× unless under 20 s. A rejected experiment is reverted, but its comparison table is kept in `docs/evaluation/experiments.md` (negative results go in the report).
6. **Established rules stay.** Changing any of the rules in CLAUDE.md requires a stated reason in the experiment's entry and a CLAUDE.md edit in the same commit. Leakage guard, held-out-only metrics, never training on imputed targets, no raw rows to the LLM and "no hallucinated numbers" are not experiment variables.
7. **Practical limits.** CPU only (GPU/TabICL deferred; `foundation.skip_reason` already skips it). 10 GB WSL cap: the eval container runs with `--memory 8g`, `--jobs 2`. One full harness run must finish in 20-30 min of wall time: datasets are sampled to at most 15,000 rows (documented per dataset; 15k keeps the app's tuning, skipped above 20k, switched on), each dataset has a 6 min kill timeout, AutoGluon (if used) runs on at most 4 datasets with a 120 s budget. The full backend suite (about 10 min) runs once per accepted change, not per experiment.
8. **Not in scope:** UI changes (the user reviews visual changes by screenshots; Task 8 only adds payload fields and records the UI follow-up), new model families, GPU runs, the forecast engine (covered only by one ground-truth check).

## Global Constraints

- `backend/app` must not import from `evaluation`; `evaluation` may import `app.*` and `tests.models.helpers` only through the public functions named in this plan. The app image (`backend/Dockerfile`, `Dockerfile.gpu`) and `backend/pyproject.toml` are not modified for the harness.
- Seeds: app 42 (unchanged), harness outer split 2024, dataset sampling 42. Everything deterministic: same code and data give the same JSON (except `seconds`).
- Never log or write dataset rows into the results JSON; results hold aggregates and column names only (same privacy habit as the app). Downloaded data lives only in `evaluation/.cache/` (git-ignored).
- Metrics reported are held-out only. Never report the "Error on training rows".
- Windows host, Docker via PowerShell: all run commands in this plan are given for PowerShell; inside the container they are POSIX.
- No uppercase caution tags or warning banners are added anywhere (user rule); any new payload field is plain data.
- Commit style: one commit per task step group, message prefixes `feat:`, `test:`, `docs:`, `exp:`; end commit messages with the attribution line the controller supplies.

## Review Focus

The inputs and conditions most likely to bite that no experiment's score table shows:

1. **Dataset drift or failed download** (an OpenML/UCI ID changes, a URL 404s, a column is renamed): the harness must report `status: "error"` with the reason for that dataset and continue, never crash the run or silently drop it. Pinned content hash in `evaluation/datasets.lock.json` flags drift. Test in Task 1/2.
2. **Target ends up leaked through the harness itself** (e.g. outer test rows cleaned with their own statistics, or the sampled frame keeping a derived column): outer scoring must use only column names and types from the training profile; test in Task 1 with a planted "target copy" column that must show as a leakage exclusion and not inflate the outer score.
3. **Tiny or degenerate datasets after the outer split** (class with fewer than 10 rows, test split with a single class, fewer than 100 train rows): recorded as `status: "skipped"` with the app's own error message; no division by zero in gain/compare. Test in Task 1.
4. **Experiments that look good only through noise**: a change whose median gain is positive but all within noise must be rejected; `compare.py` must say "tied" and reject. Test with synthetic result JSONs in Task 1.
5. **Insight claims on no-signal data**: pure-noise target must produce `weak_model=true`, no importance list presented as drivers, and no `suspiciously_good`; and a driver that is stable on one fold set and absent on another must not be claimed. Tests in Task 3 and Task 8.

---

## File Structure

```
evaluation/                         NEW top level, not part of the app
  __init__.py
  README.md                         how to build the throwaway image and run each command
  Dockerfile                        deps from backend/pyproject.toml + requirements.txt; app image untouched
  requirements.txt                  lightgbm (harness-only)
  requirements-autogluon.txt        autogluon.tabular (optional, heavy)
  spec.py                           DatasetSpec, RunRecord typed dicts (the contracts below)
  datasets/                         one module per source family + registry
    __init__.py                     REGISTRY, load_dataset(), sample_rows()
    openml_sets.py  uci_sets.py  local_sets.py
  datasets.lock.json                sha256 + shape of each downloaded file (committed)
  outer.py                          outer split + outer scoring of the returned model
  runner.py                         run_one(spec) -> RunRecord (app pipeline + outer score + references)
  references.py                     tuned LightGBM, optional AutoGluon on the same matrices
  summary.py                        payload -> RunRecord fields, gain definition
  report.py                         RunRecord list -> markdown table + JSON
  compare.py                        before/after + acceptance verdict
  run.py                            CLI: python -m evaluation.run
  tests/                            pytest, offline, small (run inside the eval container)
docs/evaluation/
  datasets.md                       per dataset: id, licence, target, niche, why, sampling
  runs/<tag>.json  runs/<tag>.md    one pair per harness run (baseline.json, exp-<name>.json, final.json)
  experiments.md                    one entry per experiment: change, table, verdict
  results.md                        FYP report: final table, before/after, discussion
backend/tests/models/test_ground_truth.py     insight-accuracy tests (marker `ground_truth`)
backend/tests/models/ground_truth_data.py     seeded generators with known truth
```

`.gitignore` gains `evaluation/.cache/`.

## Shared contracts (used by several tasks; Task 1 writes `evaluation/spec.py` first and commits it so Tasks 2 and 3 can start)

```python
# evaluation/spec.py
from dataclasses import dataclass, field
from typing import Callable, Literal, TypedDict
import pandas as pd

@dataclass(frozen=True)
class DatasetSpec:
    key: str                              # snake_case id used everywhere, e.g. "bank_marketing"
    title: str
    source: Literal["openml", "uci", "sklearn", "repo"]
    source_id: str                        # OpenML data id, UCI id, sklearn loader name, or repo-relative path
    licence: str                          # as stated by the publisher, e.g. "CC BY 4.0"
    niches: list[str]                     # app niche ids, first = primary, e.g. ["marketing"]
    target: str
    task: Literal["regression", "classification"]
    loader: Callable[["Path"], pd.DataFrame]   # cache dir -> RAW frame (no cleaning), target column present
    time_column: str | None = None        # date column, used for the harness's outer split (time) when set
    group_column: str | None = None       # repeated entity column, used for the outer split (entity) when set
    max_rows: int = 15_000
    traits: tuple[str, ...] = ()          # subset of: numeric, categorical_heavy, date, entities, leak_trap, messy, imbalanced, skewed, small
    why: str = ""                         # one sentence for docs/evaluation/datasets.md
    expect: dict = field(default_factory=dict)   # e.g. {"leak_trap": "total_amount", "kind": "detectable"}
    references: tuple[str, ...] = ("lightgbm",)  # add "autogluon" for at most 4 datasets

class RunRecord(TypedDict, total=False):
    key: str; status: Literal["ok", "skipped", "error", "timeout"]; reason: str | None
    rows_loaded: int; rows_used: int; n_inputs: int; sampled: bool
    task: str; primary_metric: str; skewed_target: bool; imbalanced: bool
    validation_kind: str
    # app, 5-fold CV
    score_mean: float; score_std: float; baseline_mean: float; gain: float; mae_gain: float | None
    models: dict            # {model: {"mean": float, "std": float, "tied": bool}}
    best_model: str; best_scoring_model: str; tied_with: list[str]
    weak_model: bool; suspiciously_good: bool
    interval: dict | None   # {"holdout_coverage", "avg_width" | "avg_set_size"} from the app's own holdout
    excluded_features: list[dict]   # [{"column", "reason"}]
    importance: list[dict]          # [{"feature", "share"}] as shown to the user
    seconds: float
    # harness-only, independent 20% split
    outer: dict             # {"n_test", "score", "baseline_score", "gain", "mae", "baseline_mae", "auc"|None,
                            #  "coverage": float|None}
    references: dict        # {"lightgbm": {"score", "gain", "seconds"}, ...}
```

Gain definition lives once, in `evaluation/summary.py::gain(task, skewed, score, baseline_score, mae, baseline_mae) -> float`.

## The dataset set (Task 2 verifies every ID by downloading; IDs below are best knowledge, a wrong ID is fixed by searching OpenML/UCI, using the dataset search MCP tool if the controller supplies results, and the replacement is recorded in `docs/evaluation/datasets.md`)

| key | source / id | niche | task, target | traits | notes |
|---|---|---|---|---|---|
| bike_sharing | OpenML 42712 (UCI Bike Sharing, CC BY 4.0) | delivery_logistics | reg `count` | date, entities no, numeric+cat | hourly demand; time column |
| nyc_taxi | OpenML 42208 (NYC green taxi Dec 2016) | delivery_logistics | reg `total_amount` | date, leak_trap (detectable-or-not: total = fare + tip + tolls), skewed | 580k rows, sampled |
| house_sales | OpenML 42092 (King County, CC0) | sales_retail | reg `price` | date, numeric, skewed | sale date as time column |
| diamonds | OpenML 42225 (ggplot2 diamonds) | sales_retail | reg `price` | categorical_heavy, skewed | |
| online_retail | UCI 352 (Online Retail, CC BY 4.0, xlsx) | sales_retail | reg `Quantity` | date, entities (`CustomerID`), messy (returns, blanks, missing ids), skewed | `Quantity × UnitPrice` trap is avoided by choosing Quantity as target |
| supply_chain_orders | repo `test-data/supply_chain_orders.csv` (synthetic, in repo) | supply_chain | reg `shipping_cost` and clf `late_delivery` (two specs: `supply_chain_cost`, `supply_chain_late`) | messy, date, imbalanced, skewed | only supply-chain file that needs no login; if a CC-licensed public one (DataCo, Mendeley) downloads without login, add it as a third spec |
| adult | OpenML 1590 (UCI Adult, CC BY 4.0) | hr | clf `class` (income >50K) | categorical_heavy | workforce demographics stand-in for HR |
| hr_attrition | OpenML IBM HR attrition (search; believed 43386) | hr | clf `Attrition` | small, imbalanced | expected near no-signal: tests honesty; drop and replace with another HR set if absent |
| credit_default | OpenML 42477 (UCI Default of credit card clients, CC BY 4.0) | finance | clf `default` | imbalanced, numeric | 30k rows, sampled |
| german_credit | OpenML 31 (credit-g, CC BY 4.0) | finance | clf `class` | small, categorical_heavy | 1000 rows |
| bank_marketing | OpenML 1461 (UCI Bank Marketing, CC BY 4.0) | marketing | clf `y` | imbalanced, categorical_heavy, leak_trap (`duration` known only after the call: a domain leak the app cannot see, recorded as an undetectable-by-design case) | |
| telco_churn | OpenML 42178 (Telco customer churn) | marketing | clf `Churn` | messy (blank `TotalCharges`), imbalanced | |
| hospital_readmission | UCI 296 (Diabetes 130-US hospitals, CC BY 4.0) | healthcare_ops | clf `readmitted` (binarised `<30` vs rest) | entities (`patient_nbr`), categorical_heavy, messy (`?` missing), imbalanced | sampled by whole patients |
| california_housing | sklearn `fetch_california_housing` | sales_retail (standard benchmark) | reg `MedHouseVal` | numeric | standard ML benchmark |
| breast_cancer | sklearn `load_breast_cancer` | healthcare_ops (standard benchmark) | clf `target` | small, numeric | standard ML benchmark |

Coverage check (Task 2 asserts it in a test): every niche above appears; both tasks; at least 3 with `date` (bike, nyc, house, online_retail, supply chain); at least 2 with `entities` (online_retail, hospital_readmission); at least 1 `leak_trap`; at least 1 `messy`.

---

### Task 1: Harness core (runner, outer holdout, summary, report, compare, CLI)

**Files:**
- Create: `evaluation/__init__.py`, `evaluation/spec.py` (contract above), `evaluation/outer.py`, `evaluation/runner.py`, `evaluation/summary.py`, `evaluation/report.py`, `evaluation/compare.py`, `evaluation/run.py`, `evaluation/Dockerfile`, `evaluation/requirements.txt` (`lightgbm>=4.5,<5`), `evaluation/README.md`
- Modify: `.gitignore` (add `evaluation/.cache/`)
- Test: `evaluation/tests/test_outer.py`, `test_summary.py`, `test_compare.py`, `test_runner.py`

**Interfaces:**
- Consumes: `app.pipeline.profile.profile_dataframe(df, niches) -> {"columns": dict, ...}`; `app.pipeline.clean.clean_dataframe(df, columns) -> (df, actions)` and `impute_counts(actions)`; `app.pipeline.stages.StageContext(columns, niches, run_id, raw_df, impute_counts, options)`; `app.models.prediction_stage.prediction_stage(df, ctx) -> StageResult(payload, artifacts)`; `app.models.features.build_dataset(df, columns, target, time_column, imputed_target) -> (X, y, task, excluded, rows_used, dropped)`; `app.kpis.timeaxis.resolve_time_axis(df, columns) -> (time_col, granularity)`; `app.models.conformal.holdout_regression/holdout_classification`; `app.models.store.load_pipeline` (read `store.py` for the exact loader name) is not needed because `runner` calls `train_and_select` through `prediction_stage` and gets the fitted pipeline from `StageResult.artifacts["model"]` via the same `store` helper.
- Produces (later tasks rely on these):
  - `evaluation.datasets.load_dataset(key: str, cache_dir: Path) -> pd.DataFrame` and `REGISTRY: dict[str, DatasetSpec]` (Task 2; Task 1 tests use a stub registry).
  - `evaluation.outer.split_outer(raw: pd.DataFrame, spec: DatasetSpec, seed: int = 2024) -> tuple[pd.DataFrame, pd.DataFrame]` (train_raw, test_raw).
  - `evaluation.outer.score_outer(payload: dict, pipeline, test_raw: pd.DataFrame, columns: dict, spec: DatasetSpec) -> dict` (the `outer` field of RunRecord).
  - `evaluation.runner.run_one(spec: DatasetSpec, raw: pd.DataFrame, *, with_references: bool = True) -> RunRecord`.
  - `evaluation.summary.gain(...)`, `evaluation.summary.summarise(payload: dict, seconds: float) -> dict` (the app-CV fields of RunRecord).
  - `evaluation.report.write_run(records: list[RunRecord], tag: str, out_dir: Path) -> None` (writes `<tag>.json` and `<tag>.md`).
  - `evaluation.compare.compare(before: list[RunRecord], after: list[RunRecord]) -> Verdict` where `Verdict` is a dataclass `{accepted: bool, reasons: list[str], rows: list[dict], medians: dict}` and `evaluation.compare.render(verdict) -> str` (markdown).
  - CLI: `python -m evaluation.run --datasets all|k1,k2 --tag NAME [--jobs 2] [--max-rows 15000] [--no-references] [--autogluon] [--out docs/evaluation/runs]` and `python -m evaluation.compare BEFORE.json AFTER.json`.

- [ ] **Step 1: Write `evaluation/spec.py` exactly as in "Shared contracts", plus empty `__init__.py`; commit `feat: evaluation contracts` (Tasks 2 and 3 start from this commit).**

- [ ] **Step 2: Write the failing tests**

```python
# evaluation/tests/test_outer.py
def test_outer_split_is_deterministic_and_disjoint(): ...        # same seed -> same rows; no row in both; 20% +- 1 row
def test_outer_split_by_time_puts_latest_rows_in_test(): ...      # spec.time_column set -> test dates all >= max train date
def test_outer_split_by_group_keeps_entities_apart(): ...         # spec.group_column set -> no id in both parts
def test_outer_score_uses_train_profile_only(): ...               # test frame with an unseen category and a blank -> no crash, finite score
def test_planted_target_copy_is_excluded_and_does_not_inflate_outer_score(): ...  # column == target -> in excluded_features, outer gain < 0.9
# evaluation/tests/test_summary.py
def test_gain_regression_uses_r2_difference(): assert gain("regression", False, 0.6, 0.0, 1, 2) == 0.6
def test_gain_skewed_uses_mae_ratio(): assert gain("regression", True, 0.1, 0.0, 5.0, 10.0) == 0.5
def test_gain_classification_uses_f1_difference(): assert round(gain("classification", False, 0.7, 0.45, 0, 0), 2) == 0.25
def test_gain_handles_zero_baseline_mae(): ...                    # returns 0.0, no ZeroDivisionError
# evaluation/tests/test_compare.py   (synthetic RunRecords)
def test_improvement_beyond_noise_is_accepted(): ...
def test_gain_inside_noise_is_tied_and_rejected(): ...            # median gain > 0 but every |delta| < noise -> accepted False, reason "no change beyond noise"
def test_one_dataset_losing_more_than_limit_rejects(): ...
def test_coverage_below_085_rejects(): ...
def test_new_weak_to_not_weak_flip_without_gain_rejects(): ...
def test_error_status_rejects(): ...
def test_time_over_budget_rejects(): ...
# evaluation/tests/test_runner.py
def test_run_one_on_repo_supply_chain_file_returns_ok_record(): ...   # test-data/supply_chain_orders.csv, target late_delivery, max_rows 1500; fields of RunRecord present; no raw values in the JSON dump
def test_run_one_records_skipped_for_degenerate_target(): ...         # one class -> status "skipped", reason is the app's message
```

- [ ] **Step 3: Run `docker compose run --rm --no-deps ... pytest evaluation/tests -q` (command in `evaluation/README.md`, Step 6); expected FAIL (modules missing).**

- [ ] **Step 4: Implement `outer.py`, `summary.py`, `runner.py`, `report.py`, `compare.py`, `run.py`.**
  - `split_outer`: time spec → sort by `time_column`, last 20% is test; group spec → `GroupShuffleSplit(test_size=0.2, random_state=seed)`; else stratified (classification) / random.
  - `runner.run_one`: profile the train frame once (`profile_dataframe(train_raw, niches)`), `clean_dataframe`, build `StageContext`, call `prediction_stage` under `time.perf_counter()`, load the fitted pipeline from `StageResult.artifacts["model"]`, then `score_outer`. Catch `PredictionError` → `status="skipped"` with `exc.message`; any other exception → `status="error"` with `type(exc).__name__` and a sanitised message (no data values). Row sampling happens before the split via `datasets.sample_rows` (Task 2); `run_one` only receives the loaded frame and truncates with the same function if `len(raw) > spec.max_rows`.
  - `score_outer`: clean test rows with `clean_dataframe(test_raw, columns)` using the training profile's `columns`; `build_dataset(cleaned, columns, target, time_column, None)` with `time_column` from `resolve_time_axis` on the training cleaned frame; select `[i["name"] for i in payload["feature_schema"]["inputs"]]`; predict. Regression: `r2`, `mae`, baseline = training-mean prediction. Classification: macro-F1 (baseline = majority class of training), ROC-AUC for binary via `predict_proba`. Coverage: `conformal.holdout_regression(params, y, pred)["holdout_coverage"]` or `holdout_classification(params, y, probs, classes)["holdout_coverage"]`, where `params` is `payload["model_record"]["metrics"]["conformal"]`; `None` when the app reported no range.
  - `summarise`: map payload to RunRecord fields (leaderboard → `models`; `payload["interval"]`/`prediction_set` → `interval`; `excluded_features`; `importance`; `validation.kind`; flags; `seconds`).
  - `compare.py`: implements decision 5 exactly; thresholds are module constants (`OUTER_NOISE = 0.02`, `LOSS_LIMIT = 0.03`, `COVERAGE_BAND = (0.85, 0.95)`, `COVERAGE_DROP = 0.03`, `TOTAL_TIME_RATIO = 1.25`, `DATASET_TIME_RATIO = 1.5`). `render` produces a per-dataset Δ table (CV gain, outer gain, seconds, flags) and the verdict with each failed rule named.
  - `run.py`: `ProcessPoolExecutor(max_workers=jobs)`, one process per dataset, per-dataset timeout 360 s → `status="timeout"`; sets `OMP_NUM_THREADS=1` in workers; writes through `report.write_run`; `--no-references` skips `references.py`.
  - `report.write_run`: JSON (sorted keys, no NaN: `null`) and a markdown table with columns `Dataset | Niche | Task | Rows | Validation | Best model | Score ± std | Baseline | Gain | Outer gain | Coverage (outer) | Flags | Seconds`; a footer with median gain (CV, outer) and counts of ok/skipped/error.

- [ ] **Step 5: Run the tests; expected all PASS.** Command: `pytest evaluation/tests -q` inside the eval container.

- [ ] **Step 6: Write `evaluation/Dockerfile` and `evaluation/README.md`.** The image is built from `python:3.12-slim`, installs the dependencies of `backend/pyproject.toml` plus `evaluation/requirements.txt`; the repo is mounted at `/work` with `PYTHONPATH=/work/backend:/work` so the harness always runs the current branch's code. README commands (PowerShell):

```powershell
docker build -f evaluation/Dockerfile -t fyp-eval .
docker run --rm --memory 8g -v "${PWD}:/work" -w /work -e PYTHONPATH=/work/backend:/work fyp-eval pytest evaluation/tests -q
docker run --rm --memory 8g -v "${PWD}:/work" -w /work -e PYTHONPATH=/work/backend:/work fyp-eval python -m evaluation.run --datasets all --tag baseline --jobs 2
```
Verify that `git status` shows no change under `backend/Dockerfile*` and `backend/pyproject.toml`.

- [ ] **Step 7: Commit** `feat: evaluation harness core with outer holdout and acceptance rules`.

---

### Task 2: Dataset registry (15 datasets, parallel with Tasks 3 and 4's authoring)

**Depends on:** Task 1 Step 1 (`spec.py`) only.

**Files:**
- Create: `evaluation/datasets/__init__.py`, `openml_sets.py`, `uci_sets.py`, `local_sets.py`, `evaluation/datasets.lock.json`, `docs/evaluation/datasets.md`
- Test: `evaluation/tests/test_datasets.py`

**Interfaces:**
- Consumes: `evaluation.spec.DatasetSpec`.
- Produces: `REGISTRY: dict[str, DatasetSpec]` (keys exactly as in the dataset table, with `supply_chain_cost` and `supply_chain_late`); `load_dataset(key: str, cache_dir: Path = Path("evaluation/.cache")) -> pd.DataFrame` (raw, post-sampling); `sample_rows(df: pd.DataFrame, spec: DatasetSpec, max_rows: int, seed: int = 42) -> tuple[pd.DataFrame, bool]` (frame, was_sampled).

- [ ] **Step 1: Write the failing tests** (offline: use the repo file and a synthetic frame for sampling; the registry-shape test runs without downloads):

```python
def test_registry_keys_and_required_fields(): ...         # every spec has licence, niches, target, why, loader; keys unique
def test_registry_covers_niches_tasks_and_traits():
    niches = {n for s in REGISTRY.values() for n in s.niches}
    assert {"sales_retail","delivery_logistics","supply_chain","hr","finance","marketing","healthcare_ops"} <= niches
    assert {s.task for s in REGISTRY.values()} == {"regression","classification"}
    assert sum("date" in s.traits for s in REGISTRY.values()) >= 3
    assert sum("entities" in s.traits for s in REGISTRY.values()) >= 2
    assert any("leak_trap" in s.traits for s in REGISTRY.values()); assert any("messy" in s.traits for s in REGISTRY.values())
    assert 12 <= len(REGISTRY) <= 16
def test_sample_rows_is_deterministic_and_keeps_whole_entities(): ...  # group spec: no entity split across kept/dropped; same seed same rows
def test_sample_rows_noop_below_cap(): ...
def test_repo_supply_chain_loads_with_target_columns(): ...  # offline
def test_niche_ids_exist_in_app(): ...                      # each niche id is a key the app knows (read app.niches loader for the valid ids)
```
Network tests are marked `@pytest.mark.network` and run by `pytest evaluation/tests -m network` once in this task.

- [ ] **Step 2: Run, expect FAIL.**

- [ ] **Step 3: Implement the loaders.** OpenML via `sklearn.datasets.fetch_openml(data_id=..., as_frame=True, data_home=cache_dir/"openml")` (no new dependency); UCI via `urllib` download of the official zip into `cache_dir/uci/<id>/` (verify the URL pattern `https://archive.ics.uci.edu/static/public/<id>/...zip`, keep a function-level constant per dataset); sklearn sets via their loaders; repo set via `test-data/supply_chain_orders.csv`. Each loader returns the raw frame with its original column names plus only these derived changes, each noted in `datasets.md`: hospital readmission target binarised (`<30` → 1); `online_retail` unchanged (returns and blanks stay: it is the messy case). Never apply the app's cleaning here. `sample_rows`: group specs sample whole entities (seeded), time specs and others sample rows uniformly (seeded) and keep the original row order.

- [ ] **Step 4: Download and verify every dataset** (`pytest evaluation/tests -m network -q`), fixing any wrong ID or URL; write `evaluation/datasets.lock.json` (`{key: {"sha256": ..., "rows": ..., "cols": ...}}` computed on the raw frame's CSV bytes); a test asserts the lock matches (drift → clear failure message, not a crash of the whole harness; `run.py` only warns).

- [ ] **Step 5: Write `docs/evaluation/datasets.md`:** one section per dataset: key, source and ID, licence, target and task, niche, rows (raw → used), sampling rule, traits, expected quirks (leak trap, no-signal), and "why chosen". State the two undetectable-by-design cases (bank `duration`, and any total that is a sum of other columns) as honest limits of the leakage guard.

- [ ] **Step 6: Run `pytest evaluation/tests/test_datasets.py -q`; PASS. Commit** `feat: evaluation dataset registry with 15 public datasets`.

---

### Task 3: Insight-accuracy tests on synthetic data with known truth (parallel with Tasks 1 and 2)

**Files:**
- Create: `backend/tests/models/ground_truth_data.py`, `backend/tests/models/test_ground_truth.py`
- Modify: `backend/pyproject.toml` only to register the marker `ground_truth` in `[tool.pytest.ini_options].markers` (marker list only; no dependency change)

**Interfaces:**
- Consumes: `tests.models.helpers.prepared(df, niches, target) -> (cleaned, ctx)`; `app.models.prediction_stage.prediction_stage(df, ctx) -> StageResult`; `app.simulate.model_whatif.build_config(prediction)`, `load_entry(pipeline, record)`, `simulate(entry, inputs)`; `app.simulate.counterfactual.suggest(entry, drivers, inputs, goal)`; `app.kpis.engine.compute_kpis(df, columns, niches, time_axis, impute_counts)`; `app.models.store` loader for the pipeline artifact. Read each signature before use.
- Produces (Task 8 and Task 9 reuse): generator functions, all seeded and returning `(df: pd.DataFrame, truth: dict)`:
  - `make_linear(n=1500, seed=0)`: `y = 3*a + 2*b + noise`, plus 4 noise columns; truth `{"drivers": ["a","b"], "signs": {"a": 1, "b": 1}, "noise": [...]}`.
  - `make_threshold(n=1500, seed=0)`: `y` jumps when `c > 0.5`, with a categorical `seg` with 2 informative levels and 3 noise columns.
  - `make_noise_target(n=1000, seed=0)`: target independent of all inputs.
  - `make_leaky(n=1500, seed=0)`: adds `copy_of_y` (y + tiny noise) and `a_times_b` product leak when `y = a*b`.
  - `make_classification(n=2000, seed=0)`: binary `churn` driven by `tenure` (negative) and `plan`, with imbalance 12%.
  - `make_sales(n=2400, seed=0)`: revenue = price × quantity with known per-region totals, monthly trend rising 2% per month, one clearly top region; truth holds exact sums, top segment, trend sign.
  - `make_seasonal_series(seed=0)`: weekly period 52 series for the forecast check.

- [ ] **Step 1: Write the failing tests** (all marked `@pytest.mark.ground_truth`; row counts kept small, each test under about 40 s so the group adds under 4 min; the marker lets Task 9 run them alone):

```python
def test_linear_drivers_are_recovered():
    # top-2 importance features == {"a","b"}; their combined share >= 0.85; each noise column share < 0.05
def test_whatif_direction_matches_truth():
    # raising a (and b) within range raises the estimate; raising a noise column changes it by < 5% of the a-effect
def test_counterfactual_changes_a_true_driver_not_noise():
    # goal {change_pct: +20}: every suggested change is on "a" or "b"
def test_threshold_driver_found_and_noise_not_claimed():
    # "c" in top importance; no noise column among features with share >= 0.10
def test_pure_noise_target_makes_no_claims():
    # weak_model is True; suspiciously_good False; importance empty OR (top feature share < 0.5 and weak_model True)
def test_leak_copy_and_product_are_excluded_or_flagged():
    # copy_of_y in excluded_features; for a*b the factors are in excluded_features with a "calculated as" reason
def test_classification_driver_and_imbalance_handled():
    # tenure in top 2; model beats baseline macro-F1 by > 0.05; imbalanced flag True; coverage within [0.8, 0.97]
def test_conformal_range_covers_about_ninety_percent_on_fresh_draw():
    # draw a fresh sample from the same generator (seed 99), score with the fitted pipeline; coverage in [0.85, 0.95]
def test_kpi_values_match_known_truth():
    # compute_kpis on make_sales: total revenue == truth sum (rel 1e-9); average order value, unit counts match
def test_kpi_trend_and_top_segment_match_truth():
    # trend delta sign positive; segments stage top region == truth top region
def test_kpi_unavailable_when_role_missing():
    # drop the quantity column: KPIs needing quantity are "unavailable" with a reason naming the role; never 0
def test_forecast_picks_seasonal_model_on_seasonal_series():
    # model_selected is a seasonal variant OR seasonal_considered is True with holdout MAE below the non-seasonal one
```
Tests that expose a real weakness of the app are written with the expected (correct) assertion and, if they fail on today's code, marked `@pytest.mark.xfail(strict=False, reason="<what is wrong>")` so Task 4's baseline records them as known gaps; Tasks 5-8 then try to turn them green. Never weaken an assertion to make it pass.

- [ ] **Step 2: Run `docker compose run --rm backend pytest tests/models/test_ground_truth.py -m ground_truth -q`; expected FAIL (generators missing).**

- [ ] **Step 3: Implement the generators in `ground_truth_data.py`** with the truth dicts above (seeded `numpy.random.default_rng`); sizes as in signatures.

- [ ] **Step 4: Run again; every test either PASSES or is xfail with a written reason. Record the list in the commit message.**

- [ ] **Step 5: Commit** `test: insight accuracy on synthetic data with known drivers`.

---

### Task 4: Baseline run and review (depends on Tasks 1, 2, 3)

**Files:**
- Create: `docs/evaluation/runs/baseline.json`, `docs/evaluation/runs/baseline.md`, `docs/evaluation/runs/baseline-groundtruth.txt`, `docs/evaluation/experiments.md` (header and the baseline entry)
- Create: `evaluation/references.py`; test `evaluation/tests/test_references.py`
- Modify: `evaluation/runner.py` (call references when `spec.references` allows)

**Interfaces:**
- Consumes: `run_one`, `REGISTRY`, `compare`.
- Produces: `evaluation.references.run_references(names: tuple[str, ...], X_train, y_train, X_test, y_test, task: str, skewed: bool, time_limit_s: int = 90) -> dict` returning `{"lightgbm": {"score", "gain", "seconds"}, "autogluon": {...} | {"skipped": reason}}`. References receive the same post-leakage-guard matrices as the app's final model, so they compare modelling quality only. `RunRecord["references"]` is filled from it. The accepted reference run for comparison is `docs/evaluation/runs/accepted.json` (a copy of the latest accepted run; Task 4 creates it from the baseline).

- [ ] **Step 1: Write the failing test** `test_lightgbm_reference_beats_mean_on_linear_data` (uses `make_linear` frame as X/y; score > 0.8; `seconds` < 30) and `test_autogluon_missing_is_skipped_not_error` (import absent → `{"skipped": "autogluon not installed"}`).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `run_references`.** LightGBM: `RandomizedSearchCV` (12 candidates, 3-fold, `n_jobs=1`, seeded) over `num_leaves, learning_rate, min_child_samples, reg_lambda, n_estimators(early stopping via fit params)`; categorical columns as pandas `category`; skewed regression fits `log1p` and optimises MAE; classification uses `class_weight="balanced"` when the app marked `imbalanced`. AutoGluon (only when `--autogluon` and installed, `presets="medium_quality"`, `time_limit` 120, `verbosity=0`) for specs whose `references` include `"autogluon"` (set on `bike_sharing`, `german_credit`, `telco_churn`, `california_housing`). Wrap each in try/except → `{"skipped": reason}`.
- [ ] **Step 4: Run the tests, expect PASS.**
- [ ] **Step 5: Run the baseline** (about 20-30 min): `python -m evaluation.run --datasets all --tag baseline --jobs 2` (add `--autogluon` after `pip install -r evaluation/requirements-autogluon.txt` inside the container if disk allows; skip with a note if the install fails). Then `pytest tests/models/test_ground_truth.py -m ground_truth -q -rx` and save its summary to `baseline-groundtruth.txt`.
- [ ] **Step 6: Review the baseline output for harness faults before trusting it:** any `error`/`timeout` records fixed (loader or runner bug) and rerun only those keys (`--datasets k1,k2 --tag baseline-fix`, merged into `baseline.json` by `python -m evaluation.report --merge`); the leak-trap datasets show the expected exclusions or `suspiciously_good`; validation kinds match traits (time for date sets, group for entity sets; if an entity set is not detected as group, record that as a finding in `experiments.md`); total wall time within 30 min (otherwise lower `max_rows` for the slowest set and note it in `datasets.md`). Copy `baseline.json` to `accepted.json`.
- [ ] **Step 7: Write the baseline entry in `experiments.md`** (table, median gain, rank of the app vs LightGBM per dataset, and a 5-line list of the weakest datasets, which guide Tasks 5-8). Commit `docs: baseline evaluation of the prediction engine`.

---

### Task 5: Experiments on numeric and date inputs (depends on Task 4; E1-E3 are sequential)

Each experiment below follows the same protocol (**Experiment protocol**): (1) implement the smallest change on a branch/commit, with unit tests; (2) `python -m evaluation.run --datasets all --tag exp-<name> --jobs 2`; (3) `python -m evaluation.compare docs/evaluation/runs/accepted.json docs/evaluation/runs/exp-<name>.json > docs/evaluation/runs/exp-<name>-verdict.md`; (4) accepted → run the full backend suite (`docker compose run --rm backend pytest`), update CLAUDE.md in the same commit, copy the run to `accepted.json`, commit `exp: <name> accepted`; rejected → `git revert`/discard the code, keep the verdict, commit `exp: <name> rejected` containing only the docs; (5) append the entry (change, why expected to help, table, verdict, any documented exception) to `docs/evaluation/experiments.md`. An experiment whose unit tests need new payload fields must keep every existing field unchanged.

**Files:**
- Modify: `backend/app/models/features.py` (E1, E2), `backend/app/models/train.py::_preprocessor` (E2, E3)
- Test: `backend/tests/models/test_features.py`, `backend/tests/models/test_train.py` (append)
- Docs: `docs/evaluation/experiments.md`, `docs/evaluation/runs/exp-*.json|md|-verdict.md`, `CLAUDE.md` (only for accepted ones)

**Interfaces:**
- Consumes: `build_dataset(...)`, `_date_parts`, `_preprocessor(X, scale, dense)`, `_candidates`.
- Produces: unchanged public signatures; `build_dataset` may return extra columns in `X` (names `<col>_month`, `<col>_dayofweek`, `<col>_days_since`), `_preprocessor` unchanged signature.

- [ ] **E1: Date features for date columns that are not the time axis.** Today `_exclusion` returns "date column (only the time axis is used)" and only the time-axis column gets `_month`/`_dayofweek`. Change: every datetime input column with ≥50% parsed values and ≥6 distinct dates yields `_month`, `_dayofweek` and `_days_since` (days since that column's minimum, on the training rows' minimum computed in `build_dataset`, a deterministic constant, no fold leakage because it is an offset). Raw dates remain excluded (leakage rule unchanged). Failing test first: `test_second_date_column_yields_date_parts` (two date columns, the non-axis one gains three parts, raw column listed in `excluded` with reason "date column (parts used instead)"); `test_time_axis_column_not_given_days_since_when_time_validated` (days-since of the validation column is dropped when `validation.kind == "time"` since it would be a pure row-order proxy). Accept/reject by the protocol; datasets that exercise it: supply_chain_*, house_sales, online_retail, bike_sharing.
- [ ] **E2: Missing-value indicators for models that cannot take NaN.** Cleaning already adds `<col>_was_missing` for 5-40% missing, but the model inputs exclude those flags (leakage guard "cleaning-added"). Change: in `_preprocessor`, `SimpleImputer(add_indicator=True)` for numeric columns with ≥5% missing in the training fold (decided from `X`, not `y`), for linear and RF only (HGB/CatBoost already handle NaN natively; they receive the NaN-preserving matrix). Test first: `test_indicator_added_only_above_five_percent_missing` (column with 20% NaN gets an indicator output column, 1% does not) and `test_missing_not_at_random_signal_is_learned` (target depends on whether `x` is missing; linear CV gain > baseline + 0.1 with the indicator, ≈ 0 without).
- [ ] **E3: Numeric transforms for skewed inputs (linear model only).** Add `PowerTransformer(method="yeo-johnson", standardize=True)` instead of `StandardScaler` for numeric inputs with |skew| > 2 on the training fold (decided per column inside a small `SkewAwareScaler` transformer defined in a new `backend/app/models/transforms.py`); trees untouched. Test first: `test_skew_aware_scaler_transforms_only_skewed_columns` and `test_linear_improves_on_lognormal_driver` (y = log(x) + noise with x lognormal: linear R2 higher with the transform by > 0.05). Accept/reject by the protocol; also check the "weak" and "tied" flags do not flip to overclaim.

- [ ] **Step final: Run the full backend suite once with the accepted set of E1-E3; commit CLAUDE.md edits** (Predictive/Model-set text: say what each accepted change does, with the numbers from the verdict).

---

### Task 6: Experiments on categorical encoding (depends on Task 5; E4-E5 sequential)

Protocol as in Task 5.

**Files:**
- Modify: `backend/app/models/train.py::_preprocessor`; Create: `backend/app/models/encoders.py`
- Test: `backend/tests/models/test_encoders.py`

**Interfaces:**
- Produces: `RareGrouper(min_count: int | float = 0.01)` (sklearn transformer: categories rarer than `max(5, 1% of fit rows)` become `"__rare__"`, fitted on the training fold only) and `InFoldTargetEncoder(smoothing: float = 20.0, cv: int = 5, task: Task)` (sklearn-compatible; during `fit_transform` encodes each row with a K-fold out-of-fold mean/class-probability of the target, smoothed toward the global mean; `transform` uses all fit rows; unseen category → global mean). Both live in `encoders.py` and are used only by `_candidates` for the `linear` and `random_forest` pipelines (HGB and CatBoost keep native handling).

- [ ] **E4: Rare-category grouping before one-hot (linear, RF).** Today `OneHotEncoder(max_categories=20)` already groups beyond 20 levels. Test first: `test_rare_grouper_fits_on_train_only` (a category present only in the test part maps to `"__rare__"` or the unseen handler, never raises), `test_rare_grouper_threshold` (levels under the threshold merge). Accept/reject by protocol.
- [ ] **E5: In-fold target encoding for high-cardinality categoricals (linear, RF).** Applies only to categorical columns with more than 12 distinct values in the training fold; lower-cardinality columns stay one-hot. Tests first: `test_target_encoder_never_uses_own_row_target` (a column that equals the row id has an encoding uncorrelated (|r| < 0.2) with y inside `fit_transform`, which is the in-fold guarantee), `test_target_encoder_unseen_category_gets_global_mean`, `test_target_encoder_binary_uses_positive_class_probability`, and `test_encoding_is_inside_cv_not_before` (a pipeline fitted in `cross_validate` yields the same scores as manual per-fold fit; no encoding statistic is computed before the split). The datasets that exercise it: adult, hospital_readmission, diamonds, bank_marketing, online_retail. Reject if hospital_readmission or online_retail (entities) gains while the outer score does not, since that pattern signals leakage through repeated entities.
- [ ] **Step final:** full backend suite; CLAUDE.md edits for accepted ones; commit.

---

### Task 7: Experiments on tuning, imbalance and blending (depends on Task 6; E6-E8 sequential)

Protocol as in Task 5.

**Files:**
- Modify: `backend/app/models/tuning.py` (E6), `backend/app/models/train.py` (E7, E8); Create: `backend/app/models/thresholds.py` (E7), `backend/app/models/blend.py` (E8)
- Test: `backend/tests/models/test_tuning.py` (append), `test_thresholds.py`, `test_blend.py`

**Interfaces:**
- Produces: `tuning.budget_for(family: str, n_rows: int, n_features: int) -> dict` (replaces fixed `BUDGET_CELLS` lookups: returns `{"rows": int, "candidates": int}`; more candidates for small data, fewer for large; same inputs same output); `thresholds.fit_threshold(y_true, proba_positive, metric="f1_macro") -> float` (binary only, chosen on out-of-fold probabilities of the in-use model, the holdout rows excluded exactly as conformal does); `blend.BlendedModel(models: list, weights: list[float], task)` with `fit`, `predict`, `predict_proba`, `classes_`, picklable.

- [ ] **E6: Tuning budgets by dataset size.** Candidates 8 → up to 16 below 3,000 rows (cheap), 8 at 3,000-10,000, 6 above; `TUNE_ROWS` unchanged. Tests first: `test_budget_is_deterministic`, `test_small_data_gets_more_candidates`, `test_budget_never_exceeds_cell_budget` (candidates × rows × features within the family's budget). Existing `@pytest.mark.tuned` tests keep passing. Accept only if outer gain improves on the ≤3,000-row datasets (german_credit, breast_cancer, hr_attrition, telco) and total time stays inside decision 5(e).
- [ ] **E7: Threshold tuning for binary macro-F1.** After the in-use model is chosen, fit a threshold on the out-of-fold probabilities already produced for conformal (`conformal.oof_predictions`), excluding the holdout rows. The deployed pipeline gets a thin wrapper `ThresholdedClassifier(pipeline, threshold)` whose `predict` applies it (probabilities unchanged, so conformal sets and what-if likely_set are unaffected). Payload gains `decision_threshold: float | None`. Candidates are compared as today on 0.5-threshold CV F1; the threshold is applied afterwards, and its benefit is measured on the holdout and the harness outer split (`outer.score` uses `predict`). Tests first: `test_threshold_recovers_minority_on_imbalanced_data` (macro-F1 on the holdout > 0.5-threshold macro-F1 by > 0.05 on `make_classification`), `test_threshold_not_changed_for_balanced_data` (|t − 0.5| < 0.1), `test_threshold_never_uses_holdout_rows`. Accept by protocol; check bank_marketing, credit_default, telco, hospital_readmission, supply_chain_late. Honesty: the leaderboard's CV F1 stays at 0.5-threshold; a note field is not added to the UI.
- [ ] **E8: Blend of the top two models, only when it beats the best single model by more than noise.** After the leaderboard, if the best two non-baseline models are not the same family, fit `BlendedModel` of the two with weights ∝ inverse held-out error from CV (regression: inverse MAE; classification: inverse (1 − F1)); it becomes a leaderboard row `blend` only if its CV primary beats the best single model by more than `max(best std, 0.01)` (skewed: MAE at least 3% lower); it participates in the tie rule with simplicity rank after `catboost`. Tests first: `test_blend_row_absent_when_not_better`, `test_blend_row_present_when_models_are_complementary` (constructed data where RF and linear each capture half of the signal), `test_blend_is_picklable_and_whatif_loadable` (`model_whatif.load_entry` works), `test_blend_conformal_uses_blend_oof`. Likely reject: the expected result per `.superpowers/model-benchmark.md` is no gain beyond noise; the rejection and its table are a valid outcome.
- [ ] **Step final:** full backend suite; CLAUDE.md edits for accepted ones; commit.

---

### Task 8: Insight stability (importance, what-if, counterfactuals) (code can be written in parallel with Tasks 5-7, but its gate runs after Task 7 because `train_and_select` is shared)

**Files:**
- Create: `backend/app/models/stability.py`
- Modify: `backend/app/models/train.py::_importance` and the result dict (new fields only); `backend/app/models/prediction_stage.py::_charts` (drop suppressed drivers from the chart); `backend/app/simulate/model_whatif.py::build_config` (drivers marked unstable are not offered as what-if drivers unless fewer than 2 remain)
- Test: `backend/tests/models/test_stability.py`; extends `test_ground_truth.py`

**Interfaces:**
- Produces: `stability.importance_stability(fold_models: list, splits: list, X, y, task, scoring: str) -> dict[str, dict]` returning, per feature, `{"share_mean": float, "share_std": float, "rank_stability": float, "stable": bool}` computed from permutation importance on each fold's held-out part (use at most 1,000 rows per fold and 3 repeats; reuse the CV fold models, no refit); `stable` = feature is in the top 10 in at least 4 of 5 folds AND its share is above 0 in at least 4 of 5 folds. `result["importance"]` items gain `stability` (`"stable"` or `"varies"`) and `share_std`; features that are not stable are removed from `result["importance"]` and listed in `result["unstable_drivers"]: list[str]`; `result["importance_stability"]` is the per-feature dict (for the chat and the report). Existing consumers read `importance[].feature/share`; those keys are unchanged.
- Consumes: `fold_models` as kept by `_evaluate(..., keep=...)`; `PRIMARY`.

- [ ] **Step 1: Write the failing tests**

```python
def test_true_drivers_are_stable_noise_is_not():        # make_linear: a, b stable; every noise column absent from importance
def test_unstable_driver_is_suppressed_and_listed():     # constructed: one feature helps in 2 of 5 folds (a regime) -> in unstable_drivers, not in importance
def test_importance_shares_still_sum_to_one_after_suppression(): ...
def test_stability_costs_less_than_ten_percent_extra_time(): ...   # mark slow; 6000 rows
def test_whatif_drivers_exclude_unstable_when_alternatives_exist(): ...
def test_pure_noise_target_has_no_stable_drivers(): ...  # complements Task 3's no-claims test
```
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `importance_stability` and wire it into `train_and_select` (after fold models are kept, before they are deleted) and `_charts`/`build_config`.** Importance shares are re-normalised after suppression. If suppression would remove every driver the importance list is empty (the UI already handles an empty list).
- [ ] **Step 4: Run the tests (PASS), then the harness gate by the Task 5 protocol:** scores must be unchanged (this task does not change models), so the verdict rule is: median gain unchanged within 0.001, time ≤ 1.1× accepted. Record on each dataset how many top-10 drivers were suppressed (new column in `report.py`: "Unstable drivers") and flag any dataset where suppression removed more than half the drivers for the discussion.
- [ ] **Step 5: Run the ground-truth group, expecting the Task 3 xfails relating to noise claims to pass or document why not; backend full suite; CLAUDE.md edit (Predictive: importance stability rule); record in `experiments.md` that the UI display of "varies" is a follow-up needing the user's screenshot review. Commit** `feat: importance stability across folds`.

---

### Task 9: Final run, before/after, report and CLAUDE.md (depends on Tasks 4-8)

**Files:**
- Create: `docs/evaluation/runs/final.json`, `docs/evaluation/runs/final.md`, `docs/evaluation/runs/final-groundtruth.txt`, `docs/evaluation/results.md`
- Modify: `CLAUDE.md` (Status section + the rules of accepted experiments, plus a "Evaluation" subsection with the run commands); `evaluation/README.md` (final commands); `docs/evaluation/experiments.md` (summary table of E1-E9: accepted/rejected)
- Modify: `evaluation/report.py` (add `python -m evaluation.report --final BASE.json FINAL.json --out docs/evaluation/results.md` generating the tables below)

**Interfaces:**
- Consumes: `baseline.json`, `final.json`, `compare.compare`, reference results, ground-truth outputs.

- [ ] **Step 1: Write the failing test** `test_final_report_contains_all_sections` (synthetic RunRecords through `report.final_report`: headings "Results", "Before and after", "Against reference models", "Insight accuracy", "Discussion", per-dataset rows for every key, medians present).
- [ ] **Step 2: Run, expect FAIL; implement `final_report`; run, PASS.**
- [ ] **Step 3: Final runs.** `python -m evaluation.run --datasets all --tag final --jobs 2 [--autogluon]`; `pytest tests/models/test_ground_truth.py -m ground_truth -q -rx > final-groundtruth.txt`; one full backend suite run (`docker compose run --rm backend pytest`) and one frontend test run only if payload fields consumed by the UI changed (they did not).
- [ ] **Step 4: Generate `results.md`:**
  1. Results table (all datasets: niche, task, rows, validation kind, best model, CV score ± std, baseline, gain, outer gain, outer conformal coverage, flags, seconds).
  2. Before/after (baseline vs final): per-dataset Δ CV gain and Δ outer gain, the medians, count improved/tied/worse, time ratio.
  3. Against references: app vs tuned LightGBM (and AutoGluon where run) on the outer split, rank per dataset, median rank.
  4. Insight accuracy: the ground-truth test table (pass / xfail with reason) before and after; leak-trap outcomes (caught / flagged / undetectable by design).
  5. Experiments table E1-E9 with verdicts.
  6. **Discussion (honest):** what improved and by how much with the noise level stated; where the app is at or below a plain tuned LightGBM and why that is acceptable (interpretability, small fixed set, speed); datasets with no signal and that the app said so (`weak_model`); leak traps the guard cannot see (bank `duration`, sums of columns); what sampling (15k rows) and the 6-minute cap hide; single seed and 80/20 outer split noise; public datasets are not the user's data; CPU only, TabICL not evaluated; limits of conformal coverage under time shift; things deliberately not claimed.
- [ ] **Step 5: Update CLAUDE.md:** Status (this work, branch, date), the Predictive / Model-set / Tuning / Validation rules exactly for what was accepted, the new payload fields (`decision_threshold`, `importance_stability`, `unstable_drivers`, and any others), and the Evaluation commands. Rules for rejected experiments are not changed.
- [ ] **Step 6: Run `compare` baseline vs final for the record; commit** `docs: final evaluation, results table and report`.

---

## Parallelism notes

- Start: **Task 1 Step 1** (spec.py, minutes) first. Then **Tasks 1, 2 and 3 run in parallel** (disjoint files: `evaluation/*` core vs `evaluation/datasets/*` vs `backend/tests/models/*`; Task 2 and Task 1 both import only `spec.py`). Task 3 needs only the app.
- **Task 4** needs 1, 2, 3 merged (it runs the harness and the ground-truth group).
- **Tasks 5, 6, 7 are strictly sequential for their gates** because each experiment is judged against the latest `accepted.json` and they share `train.py::_preprocessor`/`_candidates`. Code for Task 7 (new modules `thresholds.py`, `blend.py`) and Task 8 (`stability.py`) can be authored in parallel worktrees while earlier gates run, but each must be rebased on the latest accepted commit and its gate re-run afterwards. Harness runs are CPU-bound (10 GB cap, `--jobs 2`): do not run two harness runs at once.
- **Task 8's tests** can be written alongside Task 5; its gate comes after Task 7.
- **Task 9** is last and single-threaded.
- Per-run cost: about 20-30 min each, 8 experiments plus the baseline and final means about 10 runs; plan for roughly 4-5 hours of machine time. The drop-out path: if time is short, run E1-E3, E7 and Task 8 first (highest expected value from the earlier spike), and record E4-E6, E8 as "not evaluated" in `results.md`.

## Self-review notes (done)

- Spec coverage: harness first (T1-T4); baseline (T4); eight candidate experiments E1-E8 plus stability E9 (T5-T8); ground-truth insight tests (T3, T8); final run, before/after, discussion, CLAUDE.md (T9); practical limits (decision 7, protocol).
- Type consistency: `RunRecord`, `DatasetSpec`, `run_one`, `split_outer`, `score_outer`, `compare`, `run_references`, `importance_stability` names are used identically across tasks.
- Known unknown to resolve during execution, not in the plan: exact OpenML IDs (Task 2 verifies), the pipeline artifact loader name in `app.models.store` (Task 1 reads it), and whether the roles for `CustomerID` / `patient_nbr` are detected as entity roles so group validation fires (Task 4 Step 6 records the outcome).
