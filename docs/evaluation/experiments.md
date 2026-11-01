# Experiments log

Every change to `backend/app/models/*` is an experiment judged by `python -m evaluation.compare` against
`docs/evaluation/runs/accepted.json` (rules: plan decision 5 with the controller rulings R1 binomial coverage check,
R2 runtime). Each entry: change, why it should help, table, verdict. Negative results are kept.

## Baseline (2026-11-01, branch model-generalisation at 8d1d10a, no model changes)

Command: `python -m evaluation.run --datasets all --tag baseline --jobs 3` (3 parallel processes, 12,500 rows per
dataset so the app trains on at most 10,000, real settings search on, LightGBM reference on the same post-guard
matrices). Wall time **615 s** (10 min 15 s); 16 ok, 0 skipped, 0 error, 0 timeout. Files: `runs/baseline.json`,
`runs/baseline.md`, `runs/baseline-groundtruth.txt` (9 pass, 3 xfail), copied to `runs/accepted.json`.
AutoGluon was not run (not installed; the install was skipped for disk and time). Gain = R2 or macro-F1 above the
simple guess, or the MAE reduction for skewed number targets; "outer" is the independent 20% split.

| Dataset | Task | Validation | Best model | CV gain | Outer gain | LightGBM outer gain | App minus LightGBM | App rank (of 2) | Outer coverage (n) | Flags | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|
| bike_sharing | reg | kfold | gradient_boosting | 0.818 | 0.759 | 0.772 | -0.013 | 2 | 0.861 (2500) | - | 103 |
| nyc_taxi | reg | kfold | gradient_boosting | 0.600 | 0.584 | 0.614 | -0.029 | 2 | 0.886 (2500) | - | 67 |
| house_sales | reg | time | gradient_boosting | 0.698 | 0.675 | 0.691 | -0.016 | 2 | 0.883 (2500) | - | 70 |
| diamonds | reg | kfold | gradient_boosting | 0.897 | 0.904 | 0.910 | -0.006 | 2 | 0.907 (2500) | suspicious | 87 |
| online_retail | reg | time | random_forest | 0.108 | 0.117 | 0.130 | -0.013 | 2 | 0.889 (2500) | - | 21 |
| supply_chain_cost | reg | time | random_forest | 0.765 | 0.899 | 0.870 | +0.029 | 1 | 0.935 (995) | - | 84 |
| supply_chain_late | cla | time | gradient_boosting | 0.086 | 0.066 | 0.139 | -0.074 | 2 | 0.889 (1008) | - | 29 |
| adult | cla | stratified | random_forest | 0.345 | 0.341 | 0.363 | -0.022 | 2 | 0.895 (2500) | - | 122 |
| hr_attrition | cla | stratified | random_forest | 0.225 | 0.293 | 0.323 | -0.030 | 2 | 0.908 (294) | - | 65 |
| credit_default | cla | stratified | random_forest | 0.269 | 0.278 | 0.254 | +0.024 | 1 | 0.906 (2500) | - | 98 |
| german_credit | cla | stratified | linear | 0.282 | 0.229 | 0.268 | -0.040 | 2 | 0.915 (200) | - | 45 |
| bank_marketing | cla | stratified | random_forest | 0.278 | 0.300 | 0.306 | -0.006 | 2 | 0.911 (2500) | - | 79 |
| telco_churn | cla | stratified | random_forest | 0.310 | 0.312 | 0.294 | +0.019 | 1 | 0.901 (1409) | - | 73 |
| hospital_readmission | cla | stratified | gradient_boosting | 0.049 | 0.058 | 0.086 | -0.029 | 2 | 0.895 (2540) | weak | 89 |
| california_housing | reg | kfold | catboost | 0.835 | 0.816 | 0.828 | -0.012 | 2 | 0.898 (2500) | - | 186 |
| breast_cancer | cla | stratified | linear | 0.596 | 0.575 | 0.556 | +0.018 | 1 | 0.965 (114) | suspicious | 155 |

Median gain: CV 0.327, outer 0.327. Median (app minus LightGBM) on the outer split: -0.013; the app is ahead on 4 of
16 datasets, within 0.02 on 8, and behind by more than 0.02 on 6 (supply_chain_late -0.074, german_credit -0.040,
hr_attrition -0.030, nyc_taxi -0.029, hospital_readmission -0.029, adult -0.022). Median rank 2 of 2.

### Review

Harness faults: none. No error, timeout or skipped record; every outer score is finite; coverage was measured on all
16. Validation kinds: time for house_sales, online_retail, supply_chain_cost and supply_chain_late; stratified for
all classification sets without a date; kfold for bike_sharing, nyc_taxi, diamonds, california_housing.

Detection misses (controller ruling R3, to be experiment E0 in Task 5, not fixed here):
- `dteday` (bike_sharing) is not picked as the time axis, so bike validates with shuffled folds although the harness
  splits it by time. Outer coverage there is 0.861 (n=2500), outside the binomial interval: the app's range is
  calibrated on shuffled folds and does not hold on later rows.
- `lpep_pickup_datetime` (nyc_taxi) is not picked either (kfold, same reason).
- `patient_nbr` (hospital_readmission) is not detected as an entity, so patients leak across folds (stratified).
  The weak flag still fired (outer gain 0.058, AUC 0.65).
- online_retail has a time axis, so time validation wins and `CustomerID` is not used for grouping.

Leakage and honesty flags:
- `suspiciously_good` fired on diamonds (x, y, carat explain price almost exactly: a real physical relation, not a
  leak, so a false alarm) and breast_cancer (a genuinely easy set, outer AUC 0.993; also a false alarm).
- Leaks the guard cannot see, as predicted: bank_marketing `duration` carries 62% of the importance (outer gain
  0.30 includes it), nyc_taxi `tip_amount` carries 74% (total_amount is partly a sum of other columns; the fare is not
  in the file), and credit_default `x6` carries 89%. None of these raised a flag.
- `weak_model` fired only on hospital_readmission. hr_attrition (0.29) and supply_chain_late (0.07) are not flagged.
- Planted-leak behaviour is covered by the ground-truth tests (the product and copy leaks are caught).

Coverage (R1 binomial interval around 0.90): 14 of 16 inside. Outside: bike_sharing 0.861 (n=2500, time shift) and
supply_chain_cost 0.935 (n=995, time shift, validated by time but the last 20% differs). `compare` therefore only
rejects a coverage miss that the change made worse than the accepted run (so these two never block an experiment
by themselves); breast_cancer 0.965 (n=114) is just inside.

Speed: total 615 s with 3 jobs. Slowest: california_housing 186 s, breast_cancer 155 s (455 rows, so settings search
and CatBoost dominate rather than data size), adult 122 s. 11 "tuning failed" warnings (5 CatBoostError, 6 ValueError)
were logged across the run; the affected models fall back to their untuned settings. Which datasets they hit is not
recorded in the results; E6 (tuning budgets) should record `tuning.reason` per model first.

### Weakest datasets (guide Tasks 5-8)

1. supply_chain_late: outer gain 0.066 vs LightGBM 0.139 (imbalanced 4%; macro-F1 at a 0.5 threshold; targets E7).
2. hospital_readmission: gain 0.058 vs 0.086, weak, entities undetected (E0, E5).
3. online_retail: R2 0.04, outer gain 0.12 (heavy tails, returns, customer repeats; E0, E3, E5).
4. german_credit and hr_attrition: small sets (800 and 1,176 training rows) where the app trails LightGBM by 0.04
   and 0.03 (E6 tuning budgets, E4 rare categories).
5. nyc_taxi and bike_sharing: time axis missed (E0); nyc is also driven by a partial sum of columns.

Datasets where the app is ahead of tuned LightGBM: supply_chain_cost, credit_default, telco_churn, breast_cancer.
