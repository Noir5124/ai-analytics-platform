# Third-party licences

Runtime dependencies of the backend model engine (versions as installed in the backend image; check `pip show <name>`).

| Package | Licence | Used for |
|---|---|---|
| catboost 1.2.x | Apache-2.0 | CatBoost candidate model (native categorical handling) |
| scikit-learn | BSD-3-Clause | linear, random forest, histogram boosting, validation, tuning |
| pandas | BSD-3-Clause | data frames |
| numpy | BSD-3-Clause (plus 0BSD, MIT, Zlib, CC0 bundled parts) | arrays |
| joblib | BSD-3-Clause | model serialisation |
| statsmodels | BSD-3-Clause | forecasting (Holt-Winters) |

Later Phase 4b tasks add their own rows here (StatsForecast, TabICL, evaluation-only tools).
