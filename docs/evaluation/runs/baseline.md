# Run baseline

| Dataset | Niche | Task | Rows | Validation | Best model | Score ± std | Baseline | Gain | Outer gain | Coverage (outer) | Flags | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bike_sharing | delivery_logistics | regression | 10000* | kfold | gradient_boosting | 0.944 ± 0.004 | -0.001 | 0.818 | 0.759 | 0.86 | skewed | 102.8 |
| nyc_taxi | delivery_logistics | regression | 10000* | kfold | gradient_boosting | 0.652 ± 0.046 | -0.000 | 0.600 | 0.584 | 0.89 | skewed | 67.3 |
| house_sales | sales_retail | regression | 10000* | time | gradient_boosting | 0.856 ± 0.014 | -0.003 | 0.698 | 0.675 | 0.88 | skewed | 69.5 |
| diamonds | sales_retail | regression | 9997* | kfold | gradient_boosting | 0.974 ± 0.003 | -0.001 | 0.897 | 0.904 | 0.91 | suspicious, skewed | 87.0 |
| online_retail | sales_retail | regression | 9918* | time | random_forest | 0.041 ± 0.043 | -0.003 | 0.108 | 0.117 | 0.89 | skewed | 20.9 |
| supply_chain_cost | supply_chain | regression | 3914 | time | random_forest | 0.299 ± 0.352 | -0.006 | 0.765 | 0.899 | 0.93 | skewed | 84.3 |
| supply_chain_late | supply_chain | classification | 3998 | time | gradient_boosting | 0.575 ± 0.017 | 0.489 | 0.086 | 0.066 | 0.89 | imbalanced | 28.6 |
| adult | hr_employee | classification | 9995* | stratified | random_forest | 0.777 ± 0.010 | 0.432 | 0.345 | 0.341 | 0.90 | imbalanced | 122.2 |
| hr_attrition | hr_employee | classification | 1176 | stratified | random_forest | 0.681 ± 0.034 | 0.456 | 0.225 | 0.293 | 0.91 | imbalanced | 64.6 |
| credit_default | finance | classification | 9998* | stratified | random_forest | 0.706 ± 0.008 | 0.437 | 0.269 | 0.278 | 0.91 | imbalanced | 97.8 |
| german_credit | finance | classification | 800 | stratified | linear | 0.694 ± 0.050 | 0.412 | 0.282 | 0.229 | 0.92 | - | 45.5 |
| bank_marketing | marketing | classification | 10000* | stratified | random_forest | 0.747 ± 0.017 | 0.469 | 0.278 | 0.300 | 0.91 | imbalanced | 78.6 |
| telco_churn | marketing | classification | 5620 | stratified | random_forest | 0.734 ± 0.012 | 0.424 | 0.310 | 0.312 | 0.90 | imbalanced | 72.7 |
| hospital_readmission | healthcare_ops | classification | 9960* | stratified | gradient_boosting | 0.522 ± 0.014 | 0.473 | 0.049 | 0.058 | 0.90 | weak, imbalanced | 88.7 |
| california_housing | sales_retail | regression | 10000* | kfold | catboost | 0.833 ± 0.006 | -0.001 | 0.835 | 0.816 | 0.90 | - | 186.1 |
| breast_cancer | healthcare_ops | classification | 455 | stratified | linear | 0.981 ± 0.014 | 0.385 | 0.596 | 0.575 | 0.96 | suspicious | 155.0 |

Median gain: CV 0.327, outer 0.327. Datasets: 16 ok, 0 skipped, 0 error, 0 timeout. `*` = sampled rows.
