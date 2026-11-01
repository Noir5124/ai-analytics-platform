# Evaluation datasets

Sixteen specs from fifteen public datasets (the repo's supply-chain file serves two targets). Every dataset was
downloaded and checked on 2026-11-01; `evaluation/datasets.lock.json` holds a hash, row count and column count of
each raw frame (a changed download is a warning in the harness and a failing `-m network` test).

Rules that apply to all of them:

- Loaders return the raw frame with original column names. The app's cleaning is never applied by the loader.
  Category columns from OpenML are turned into plain text, as a CSV upload would arrive. Other changes are listed per dataset.
- Every dataset is capped at 12,500 rows (`max_rows`), so the app trains on at most 10,000 rows and the outer test part has at most 2,500 (controller ruling R2: keeps a full run within about 25 minutes). The cap is applied before the outer 80/20 split: uniform
  seeded row sampling (seed 42, original order kept); for specs with a repeated entity (`group_column`) whole
  entities are sampled, and a row without an entity id counts as its own entity.
- Outer split (seed 2024): by time (latest 20%) when the spec has a `time_column`, by entity when it has only a
  `group_column`, else stratified (classification) or random.
- Niche ids are the app's (`hr_employee`, not `hr`).

| Key | Source and id | Niche | Target (task) | Rows (raw, used by harness) | Traits |
|---|---|---|---|---|---|
| bike_sharing | UCI 275 (hour.csv) | delivery_logistics | cnt (reg) | 17,379 -> 12,500 | date, numeric |
| nyc_taxi | OpenML 42208 | delivery_logistics | total_amount (reg) | 581,835 -> 12,500 | date, leak_trap, skewed |
| house_sales | OpenML 42092 | sales_retail | price (reg) | 21,613 -> 12,500 | date, skewed |
| diamonds | OpenML 42225 | sales_retail | price (reg) | 53,940 -> 12,500 | categorical_heavy, skewed |
| online_retail | UCI 352 | sales_retail | Quantity (reg) | 541,909 -> about 12,500 (whole customers) | date, entities, messy |
| supply_chain_cost | repo `test-data/supply_chain_orders.csv` | supply_chain, sales_retail | shipping_cost (reg) | 5,040 -> 5,040 | messy, date, skewed |
| supply_chain_late | same file | supply_chain, sales_retail | late_delivery (clf) | 5,040 -> 5,040 | messy, date, imbalanced |
| adult | OpenML 1590 | hr_employee | class (clf) | 48,842 -> 12,500 | categorical_heavy |
| hr_attrition | OpenML 43893 | hr_employee | Attrition (clf) | 1,470 -> 1,470 | small, imbalanced |
| credit_default | OpenML 42477 | finance | y (clf) | 30,000 -> 12,500 | imbalanced, numeric |
| german_credit | OpenML 31 | finance | class (clf) | 1,000 -> 1,000 | small, categorical_heavy |
| bank_marketing | UCI 222 (bank-full.csv) | marketing | y (clf) | 45,211 -> 12,500 | imbalanced, categorical_heavy, leak_trap |
| telco_churn | OpenML 42178 | marketing | Churn (clf) | 7,043 -> 7,043 | messy, imbalanced |
| hospital_readmission | UCI 296 | healthcare_ops | readmitted (clf) | 101,766 -> about 12,500 (whole patients) | entities, categorical_heavy, messy, imbalanced |
| california_housing | scikit-learn `fetch_california_housing` | sales_retail | MedHouseVal (reg) | 20,640 -> 12,500 | numeric |
| breast_cancer | scikit-learn `load_breast_cancer` | healthcare_ops | target (clf) | 569 -> 569 | small, numeric |

## Replacements and corrections to the plan's table

The plan said its IDs were "best knowledge"; these were wrong or unsuitable and were replaced after downloading:

- **bike_sharing**: OpenML 42712 downloads fine but has no date column (only year/month/hour/weekday), so there is no time axis for the outer split. Replaced with the UCI Bike Sharing dataset (UCI 275, `hour.csv`, CC BY 4.0), which has `dteday`.
- **hr_attrition**: OpenML 43386 is a Spotify dataset. Replaced with OpenML 43893 (IBM employee attrition, 1,470 rows, target `Attrition`; OpenML also lists versions 43894 and 43896 of the same data).
- **bank_marketing**: OpenML 1461 and 45065 have anonymised column names (V1..V16), which would hide `duration` from the role matcher and make the leak trap meaningless. Replaced with UCI 222 (`bank-full.csv`, named columns, target `y`).
- **hospital_readmission** is UCI 296; the plan's "OpenML id 296" reading would be Ailerons, so it is loaded from UCI only.
- **credit_default**: the target is `y` (not `default`).
- **telco_churn**: this OpenML version already has `TotalCharges` as a number with missing values; the messiness is the missing cells, not text.
- **Supply chain**: the repo file is the only one used. DataCo (Kaggle/Mendeley) needs a login, so no third supply-chain spec was added.

## Per dataset

### bike_sharing
UCI 275, `hour.csv`, CC BY 4.0. Hourly bike rental counts 2011-2012 with calendar and weather inputs. Target `cnt`,
time column `dteday`. **Derived changes:** `instant` (row counter) removed; `casual` and `registered` removed because
`casual + registered = cnt` makes the target a sum of two inputs. Sampling: uniform 12,500 of 17,379 rows.
Quirk: the app's role matcher does not recognise `dteday` as a date role in the delivery_logistics niche, so the app
validates with shuffled folds even though the harness splits the outer part by time (see the baseline findings).
Why: demand regression with a time axis and mixed numeric and categorical inputs.

### nyc_taxi
OpenML 42208 (NYC green taxi trips, December 2016), public NYC TLC data. Target `total_amount`, time column
`lpep_pickup_datetime`. **Derived change:** the two datetime columns arrive wrapped in quote marks from the ARFF file
and the quotes are stripped. The file has no fare or distance column, so the total is only partly a sum of
`tip_amount`, `tolls_amount`, `extra`, `mta_tax` and `improvement_surcharge`. Sampling: uniform 12,500 of 581,835 rows.
Why: large real trip log, skewed target, partial sum-of-columns trap.

### house_sales
OpenML 42092 (King County house sales 2014-2015), CC0. Target `price`, time column `date` (strings such as
`20141013T000000`). Sampling: uniform 12,500 of 21,613. Why: sales with a sale date and a skewed price.

### diamonds
OpenML 42225 (ggplot2 diamonds), public domain. Target `price`. Sampling: uniform 12,500 of 53,940. Why: categorical
grades and physical measures with a skewed target.

### online_retail
UCI 352 (Online Retail, 2010-2011), CC BY 4.0, read from the xlsx once and cached as csv. Target `Quantity`, time
column `InvoiceDate`, entity column `CustomerID` (24.9% missing). Returns (negative quantities), blanks and missing
customer ids stay in: this is the messy case. `Quantity x UnitPrice` would be a revenue trap, so Quantity is the
target. Sampling: whole customers (rows without an id count as one entity each) up to 12,500 rows.

### supply_chain_cost and supply_chain_late
The repo's own `test-data/supply_chain_orders.csv` (synthetic, 5,040 rows, generated by
`test-data/generate_supply_chain.py`). Targets `shipping_cost` (regression, very skewed, 2% missing) and
`late_delivery` (classification, 4.3% late). Time column `order_date`. No sampling. Why: the project's own messy file
and the Supply Chain niche.

### adult
OpenML 1590 (UCI Adult), CC BY 4.0. Target `class` (income above 50K). Used as the HR/workforce stand-in. Sampling:
uniform 12,500 of 48,842.

### hr_attrition
OpenML 43893 (IBM HR employee attrition), ODbL + DbCL. Target `Attrition` (16% yes). Contains constant columns
(`EmployeeCount`, `Over18`, `StandardHours`) and an employee number. Expected to be a modest-signal problem, which
tests that the app says so. No sampling.

### credit_default
OpenML 42477 (UCI Default of credit card clients), CC0 on OpenML (UCI lists CC BY 4.0). Target `y` (22% default).
Column names are uninformative (`x1`..`x23`), so roles cannot help. Sampling: uniform 12,500 of 30,000.

### german_credit
OpenML 31 (credit-g), CC BY 4.0. Target `class` (good/bad, 30% bad). 1,000 rows: the small-data case. No sampling.

### bank_marketing
UCI 222, `bank-full.csv`, CC BY 4.0. Target `y` (11.7% subscribed). `duration` (call length) is only known after the
call and so leaks the outcome. Sampling: uniform 12,500 of 45,211.

### telco_churn
OpenML 42178, public. Target `Churn` (26.5% churn). `TotalCharges` has missing values. No sampling.

### hospital_readmission
UCI 296 (Diabetes 130-US hospitals 1999-2008), CC BY 4.0. **Derived change:** target `readmitted` is binarised
(`<30` days -> 1, otherwise 0; 11.2% positive). Entity column `patient_nbr` (71,518 patients in 101,766 encounters);
`?` marks missing values in many columns. Sampling: whole patients up to 12,500 rows.

### california_housing
scikit-learn `fetch_california_housing` (StatLib, Pace and Barry 1997). Target `MedHouseVal`. Sampling: uniform
12,500 of 20,640. A standard benchmark.

### breast_cancer
scikit-learn `load_breast_cancer` (UCI WDBC, CC BY 4.0). Target `target`. 569 rows, strong signal. A standard small benchmark.

## Honest limits of the leakage guard

Two kinds of leak are undetectable by the app by design, and the evaluation records them rather than hiding them:

1. **A domain leak** that the data alone does not reveal: bank_marketing's `duration` is known only after the call
   has happened. It looks like any other numeric input.
2. **A total that is a sum of other columns** when the parts are not all present or not correlated enough to trip
   the formula check: nyc_taxi's `total_amount` is partly `tip_amount + tolls_amount + extra + ...` but the fare itself
   is missing from the file.

## Coverage

All seven niches appear (sales_retail, delivery_logistics, supply_chain, hr_employee, finance, marketing,
healthcare_ops); both tasks; five datasets with a date column (bike_sharing, nyc_taxi, house_sales, online_retail,
supply chain x2); two with repeated entities (online_retail, hospital_readmission); two leak traps (bank_marketing,
nyc_taxi); messy data in online_retail, supply chain, telco_churn and hospital_readmission. A test asserts this.
