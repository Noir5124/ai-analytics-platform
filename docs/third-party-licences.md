# Third-party licences

Runtime dependencies of the backend model engine (versions as installed in the backend image; check `pip show <name>`).

| Package | Licence | Used for |
|---|---|---|
| catboost 1.2.x | Apache-2.0 | CatBoost candidate model (native categorical handling) |
| scikit-learn | BSD-3-Clause | linear, random forest, histogram boosting, validation, tuning |
| pandas | BSD-3-Clause | data frames |
| numpy | BSD-3-Clause (plus 0BSD, MIT, Zlib, CC0 bundled parts) | arrays |
| joblib | BSD-3-Clause | model serialisation |
| statsmodels | BSD-3-Clause | statistical model support (statsforecast dependency) |
| statsforecast 2.1.x | Apache-2.0 (PyPI metadata: "Apache Software License 2.0") | auto-selected forecasting (AutoETS, AutoARIMA, AutoTheta); needs no numba. Also pulls in coreforecast, fugue, utilsforecast, cloudpickle, threadpoolctl, tqdm (permissive licences) |

Later Phase 4b tasks add their own rows here (evaluation-only tools).

## Optional GPU image (`backend/Dockerfile.gpu`, compose profile `gpu`)

Not installed in the default CPU image. Verified against the packages as published on PyPI (2026-10-23).

| Package | Licence | Used for |
|---|---|---|
| tabicl 2.2.x | BSD-3-Clause (the `forecast/` sub-package, unused here, is derived from TabPFN-TS and Apache-2.0) | TabICL candidate: pretrained tabular foundation model (classifier and regressor) |
| TabICL weights (`jingang/TabICL` on Hugging Face: `tabicl-classifier-v2-20260212.ckpt`, `tabicl-regressor-v2-20260212.ckpt`) | bsd-3-clause (Hugging Face model-card metadata) | pretrained checkpoints, downloaded once at image build, then `HF_HUB_OFFLINE=1` |
| torch 2.6.0 (CUDA 12.4 wheels) | BSD-3-Clause | runs TabICL |
| nvidia-* CUDA runtime wheels (pulled in by torch) | NVIDIA proprietary licence (redistribution of the runtime libraries permitted) | CUDA runtime, cuDNN, cuBLAS |
| einops, huggingface-hub, psutil, scipy, tqdm | MIT, Apache-2.0, BSD-3-Clause, BSD-3-Clause, MPL-2.0/MIT | tabicl dependencies |

TabICL facts that shaped the integration: scikit-learn-style `TabICLClassifier` and `TabICLRegressor` (in-context learning:
`fit` stores the training rows and weights, prediction does the work); needs `torch>=2.2`; default checkpoints are fetched
from Hugging Face into `HF_HOME`; the library enforces no row limit (the app caps it at 20,000 rows and 500 features).
