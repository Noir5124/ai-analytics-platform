# How Horizon works

Horizon is a web platform for analysing business data. You sign in, upload a spreadsheet, say what kind of business
it comes from, and tick the analyses you want. You get back:

- a cleaned copy of the data
- a quality report
- KPIs
- charts
- predictions
- a forecast
- a what-if simulator
- an AI assistant that answers questions about the results

This document explains how the site works and why each model was chosen. The README covers setup and running.
The detailed rules are in [`CLAUDE.md`](../CLAUDE.md), and the visual design is in [`DESIGN.md`](../DESIGN.md).

---

## 1. The one rule behind everything

**Every number is computed by code, never guessed by an AI.**

KPIs, metrics, predictions, ranges and forecasts are all produced by deterministic Python code (pandas,
scikit-learn, CatBoost, StatsForecast), and the same data always gives the same numbers. The AI assistant (Gemini)
only reads those stored results and explains them. If a number isn't in the results, the assistant has to say it's
not available. The app checks every number in its reply against the stored results anyway.

Four smaller rules follow from that one:

| Rule | What it means in practice |
|---|---|
| KPIs need evidence | A KPI is shown only when the columns it needs are confidently identified; otherwise it says "not available, missing <column type>". It never shows 0 or a guess. |
| Honest scores | Model accuracy is always measured on rows the model never saw, and always shown next to a "simple guess" so you can tell if the model actually helps. |
| Privacy | The AI never receives raw rows, only aggregates such as totals, averages and scores. Each user can see only their own data. Uploaded files are encrypted on disk. |
| Capability-aware | Analyses the data can't support are greyed out with a reason, e.g. "Forecasting needs a date column". |

---

## 2. The user flow

```mermaid
flowchart LR
    A[Sign in] --> B[Upload CSV / Excel<br/>+ choose 1-3 niches]
    B --> C[Review column roles<br/>optional: AI role suggestions]
    C --> D[Feature checklist<br/>capability-aware]
    D --> E[Run in background<br/>progress stepper]
    E --> F[Results dashboard<br/>Overview, Quality, Cleaning,<br/>KPIs, Analytics, Predictions, What-if]
    F --> G[Ask the assistant<br/>cited, checked answers]
    F -. sidebar log .-> F
```

1. **Sign in.** Accounts use argon2-hashed passwords. You get a short-lived access token, held in memory, and a
   refresh cookie that JavaScript can't read.
2. **Upload.** You can upload CSV or Excel files up to about 50 MB.
   - Each file is checked by extension, by its first bytes (its real file type) and by size.
   - It is stored encrypted under a randomly generated name.
   - You choose 1–3 *niches*, such as Supply Chain + Sales/Retail. The first one is the main niche.
3. **Column roles.** Horizon guesses what each column means from its name and values, e.g. `delivery_date` is a
   delivery date and `unit_price` is a price.
   - You can correct any guess.
   - The AI can also suggest roles for columns that still have none. It sees only column names and types, never
     values, and nothing changes until you accept a suggestion and save.
4. **Checklist.** You tick the analyses to run. Anything the data can't support is disabled with a reason.
5. **Run.** The analysis runs in the background (queued → running → done/failed) while the page shows live progress.
   Every run is listed in the sidebar log, and clicking one reopens its results.
6. **Results.** The tabs are Overview, Data Quality, Cleaning Report, KPIs, Analytics, Predictions and What-if.
7. **Assistant.** The "Ask the assistant" drawer answers business questions about that run, with links to the KPI
   or chart each fact came from.

---

## 3. System architecture

```mermaid
flowchart TB
    subgraph Browser
        UI[React + TypeScript SPA<br/>Tailwind, Recharts, TanStack Query]
    end
    subgraph Backend[FastAPI backend]
        AUTH[auth/]
        DS[datasets/<br/>upload, profile, roles]
        RUNS[runs/<br/>queue + thread pool]
        PIPE[pipeline/<br/>clean, quality, KPIs, analytics]
        MODELS[models/<br/>prediction, forecast, conformal]
        SIM[simulate/<br/>what-if, counterfactuals]
        CHAT[chat/<br/>LLM providers, tools, verifier]
    end
    DB[(PostgreSQL<br/>results as JSONB)]
    FILES[(Encrypted file store<br/>per-user folders)]
    LLM[Gemini / Claude / OpenAI / Ollama]

    UI <-->|JSON over HTTPS| AUTH & DS & RUNS & SIM & CHAT
    RUNS --> PIPE --> MODELS
    DS & RUNS & PIPE & MODELS & SIM & CHAT --> DB
    DS & PIPE & MODELS --> FILES
    CHAT -->|aggregates only| LLM
```

- **Frontend:** React + TypeScript (Vite), Tailwind CSS, Recharts and React Router.
  - Light and dark themes are built on one set of colour variables.
  - Ctrl+K opens a command palette.
- **Backend:** FastAPI with pandas, scikit-learn, CatBoost and StatsForecast. It has one module per job: `auth`,
  `datasets`, `pipeline`, `models`, `simulate`, `chat`, `runs`.
- **Database:** PostgreSQL, with Alembic migrations. Each analysis stage saves its result as one JSON document.
- **Background jobs:** a small worker pool (2 workers by default) plus a status table. The browser polls for progress,
  so no separate queue server (Redis or Celery) is needed.
- **Running:** everything runs locally with Docker Compose (frontend, backend, database). An optional GPU profile adds
  the deep-learning model.

---

## 4. The analysis pipeline

Each analysis is a **stage**, and stages run in a fixed order. Stages are isolated from each other: if one fails, the
run finishes as `partial` and shows the other results plus a readable error for the stage that failed.

```mermaid
flowchart LR
    P[Profile<br/>on upload] --> C[Cleaning] --> Q[Data quality] --> K[KPIs]
    K --> AN[Analytics<br/>distributions, correlations,<br/>segments, trends, top/bottom]
    AN --> PR[Prediction]
    PR --> FC[Forecast]
    FC --> W[What-if setup]
```

### 4.1 Profiling (at upload)

- Each column's type is detected: number, date, category, ID, free text or yes/no.
- The column is matched to one of about 100 business roles (revenue, delivery date, carrier, and so on). Matching
  compares column-name words and checks that the values are plausible: a latitude must lie between −90 and 90, a
  price can't be negative.
- Every column also gets a *usage*:

| Usage | Meaning |
|---|---|
| `kpi_role` | the column has a business role |
| `measure` | a number |
| `dimension` | a category to group by |
| `flag` | yes/no |
| `time` | a date |
| `excluded` | an ID or free text, never analysed |

- Profiling also works out which analyses are possible, which is what drives the checklist.

### 4.2 Cleaning

Cleaning is fixed and fully logged. Every action appears in the Cleaning Report.

- **Missing values:**
  - under 5% missing: filled with the median (numbers) or the most common value (categories);
  - 5–40% missing: filled the same way, and a `<column>_was_missing` flag is added so the gap stays visible;
  - over 40% missing: the column is dropped.
- **Dates are never filled in**, and ID and text columns are never touched.
- **Outliers** are flagged with the 1.5 × IQR rule, never removed. ID, latitude/longitude, rating and low-variety
  columns are skipped.
- Column names are never changed. The cleaned file is saved, encrypted, for each run.

### 4.3 Data quality

The data is scored on five dimensions, before and after cleaning:

- completeness
- validity
- uniqueness
- consistency
- timeliness

A dimension with nothing to measure is left out rather than given a default score of 100. The Overview shows the
score as before → after, plus a dumbbell chart and the top issues.

### 4.4 KPIs

- Each niche template defines 6–10 KPIs, such as on-time delivery rate, average shipping cost or profit margin. Each
  KPI has a formula and the column roles it needs.
- Formulas are parsed by a safe expression reader that accepts only arithmetic and known functions, never arbitrary
  code.
- **Time axis:** the main date column. Periods are weekly when the data spans 90 days or less, monthly up to 3 years,
  and quarterly beyond that.
- **Changes over time:** compare the last two *complete* periods, e.g. "Sep vs Aug". A half-finished last period is
  shown dashed and never used for a change. Changes in percentage KPIs are given in points.
- **No made-up figures:** if a KPI's columns are missing, it shows "not available" with the reason. If any of its
  values were filled in during cleaning, it says "up to N values were filled in".

### 4.5 Descriptive analytics

There are five optional analyses: distributions, correlations, segments, trends, and top/bottom performers. A small
chart engine picks the chart type from the shape of the data:

| Kind of data | Chart |
|---|---|
| A total split into 6 groups or fewer | donut |
| Averages or rates | lollipop chart |
| A total split into more than 6 groups | ranked bars |
| Change over time | line or area |

Every chart has a one-line plain-English insight, written by code rather than by AI.

Privacy floor:

- Category columns with over 200 values, or where over half the values are unique, are skipped.
- Groups smaller than 5 rows are merged into "Other" or left out.
- Scatter plots are sampled to at most 500 points and flagged so they are never sent to the AI.

### 4.6 Prediction

Prediction learns from the dataset to predict a chosen target column. The target can be a number, such as
`shipping_cost`, or a category, such as `late_delivery`.

**1. Leakage guard.** Inputs that would give away the answer are removed, each with a stated reason:
- the target itself, IDs, free text, raw dates and columns added by cleaning;
- known formulas, e.g. revenue = price × quantity, or a "late" flag computed from delivery vs promised time;
- any input that tracks the target almost perfectly (|correlation| ≥ 0.98, or one column alone predicts it with
  ≥ 0.98 accuracy);
- for number targets, a ratio or product of two columns, e.g. `cost_per_km = shipping_cost ÷ distance_km`.

**2. No learning from filled-in answers.** Rows whose target was missing before cleaning are dropped. The model never
learns from a value the app filled in itself.

**3. Testing that matches the data.** The testing method is chosen per dataset:

| When | Method | Why |
|---|---|---|
| A date column exists | Learn from the past, test on later periods (latest 20% held out) | Real use means predicting the future |
| The same customer, product, employee and so on repeats | Keep each entity entirely in training *or* in testing | Stops the model "recognising" an entity it has already seen |
| Otherwise | Random 5-fold split, with class balance preserved for categories | Standard and fair |

**4. Compare several models** (section 5), each scored 5 times on held-out rows (mean ± spread). The scoring metric
depends on the target:
- R² for numbers;
- macro-F1 for categories, which counts every class equally so a rare outcome isn't ignored;
- typical error (MAE) for numbers with a few huge values.

**5. Light tuning.** The two boosting models get a small, fixed hyperparameter search. It runs *inside* each training
fold, so the test fold is never seen.

**6. Pick the model.**
- Models whose scores are within normal test-to-test variation of the best are marked **tied**.
- Among tied models, the simplest is used, because it's faster, steadier on new data and easier to explain.
- The order from simplest is: linear, random forest, gradient boosting, CatBoost, then the deep-learning model.

**7. Prediction ranges** (section 5.4). Every number prediction comes with a 90% range, and every category prediction
with a short list of likely outcomes. Their real hit rate is measured on rows the model never saw.

**8. Honesty flags.**
- **weak:** the model barely beats the simple guess.
- **suspiciously good:** the score is 0.95 or higher, or two inputs carry almost all the importance, which usually
  means a leak.
- **Fit badge:** good, overfitting, no signal or unstable, from comparing training error with held-out error.

**9. Business-first display.**
- A plain answer: "Yes", "Yes, with caution", "Yes, as a rough guide" or "Not reliably".
- A worked example, e.g. "for an estimate of 240, the real value is usually between 193 and 299".
- The top drivers as sentences, with the note "patterns, not causes".
- Everything else, including the model comparison table and the charts, sits under a collapsed **How we know this**
  section.

### 4.7 Forecast

- Forecasting needs at least 12 complete periods of history and never fits the half-finished last period. Small gaps
  (10% or less) are interpolated.
- Three classical models are tried, AutoETS, AutoARIMA and AutoTheta, plus their seasonal versions when there are at
  least two full yearly cycles.
- Each model is scored on the most recent periods, held back. The most accurate one is refitted on the full history.
- The result shows 80% and 95% bands, which model was chosen, and why.

### 4.8 What-if and goal suggestions

- **What-if:** move up to 6 key inputs, using one-click presets or sliders, and the chosen model re-scores the
  estimate.
  - Inputs stay within the range seen in the data.
  - Values outside the usual range (5th to 95th percentile) are flagged.
  - Every result is labelled an estimate and comes with its range.
- **"How could we reach this goal?"** For a goal such as "shipping cost down 10%" or "late delivery = no", a fixed,
  repeatable search tries every single-input change on a 21-step grid, then pairs of the best ones.
  - It suggests up to 3 options, each changing at most 2 inputs and as few as possible, within at most 300 model runs.
  - Every suggestion carries the note: *"Suggestions show associations in your data, not proven causes."*
- **Fallback:** if no model could be trained, what-if switches to formula mode and scales the KPI inputs by
  percentages.

### 4.9 The AI assistant

```mermaid
sequenceDiagram
    participant U as User
    participant O as Orchestrator
    participant L as LLM (Gemini)
    participant T as Read-only tools
    participant V as Verifier
    U->>O: "What drives shipping_cost?"
    O->>L: question + system rules + tool list
    L->>O: call get_model_summary
    O->>T: read stored results (owner-checked)
    T->>O: aggregates only (no raw rows, capped size)
    O->>L: tool data
    L->>O: answer with [model:prediction] markers
    O->>V: check every number against tool data
    V->>O: citations + any unverified numbers
    O->>U: answer, citation chips, "Unverified" chip if needed
```

- **Pluggable provider:** Gemini is used by default (`gemini-3.5-flash`). Claude, OpenAI and Ollama adapters exist, and
  you choose one with `LLM_PROVIDER` in `.env`. The key stays in `.env`; it is never logged and never sent to the
  browser.
- **Read-only tools only:** run overview, KPIs, quality report, segment breakdown, trend, model summary, forecast,
  what-if, and goal suggestions. Tools can read results but never change anything.
- **Privacy filter:** each tool's output is stripped of sampled points and held-out rows, and capped at 12,000
  characters.
- **Number checking:** every number in the reply must match a value the tools returned, allowing for rounding, k/M/bn
  and percentages. Small counts (10 or less) and years are skipped. Any number that fails is shown under an
  "Unverified" chip; nothing is silently rewritten.
- **Citations:** answers link to the KPI, chart or tab each fact came from.
- **Limits:**
  - 20 requests per minute per user;
  - at most 3 rounds of lookups per answer, with up to 4 lookups per round;
  - the last 20 messages kept as history;
  - automatic retry when the provider is busy;
  - a hard time limit per answer.
- **Safety:** tool data is marked to the model as data, not instructions. A reply can't consist only of tool-call
  text, and unknown tool names are rejected with the list of valid ones.

---

## 5. Why these ML and DL models

These choices came from experiments, not from habit. A benchmark spike (`.superpowers/model-benchmark.md`) tested the
app's own pipeline on known datasets, plus XGBoost, LightGBM, ExtraTrees and tuned variants. Models were kept only
where they **measurably helped without overfitting**.

### 5.1 The prediction models

| Model | Why it is in the set | What it is good at |
|---|---|---|
| **Simple guess** (average or most common value) | The honesty anchor. Every score is shown next to it, so a model that doesn't beat it is flagged "weak". | Shows whether the data has any signal |
| **Linear** (Ridge / Logistic regression) | The benchmark showed it is often the best on small or mostly linear data, e.g. diabetes R² 0.48 and breast cancer 97% accuracy, beating every tree model. It is the simplest to explain. | Small datasets, straight-line relationships, clear explanations |
| **Random forest** (bounded: limited depth and leaf size) | Robust with almost no tuning and rarely overfits badly. The *bounded* version was chosen because the default version memorised training data (gap up to 0.49). | Mixed data, interactions, noisy business tables |
| **Gradient boosting** (*regularised* HistGradientBoosting) | Often the most accurate on medium and large data. The default settings overfit heavily in the benchmark (training F1 = 1.000), so it uses early stopping, small trees (15 leaves), at least 20 rows per leaf and L2 regularisation. | Larger datasets with non-linear patterns |
| **CatBoost** | Handles category columns natively, without one-hot encoding, and its ordered boosting is resistant to overfitting. It won on California housing in the evaluation. | Business data with many category columns (carrier, region, product type) |
| **TabICL** (deep learning, GPU only) | A pretrained *tabular foundation model*. It learns from the dataset "in context" without training, and is strong on small and medium tables where classic ML struggles. It was chosen over TabPFN because of TabPFN's licence for newer versions and its memory needs: TabICL fits the project's 4 GB GTX 1650. | Small or medium datasets, up to 20,000 rows and 500 inputs |

**Why not XGBoost, LightGBM or ExtraTrees?** In the benchmark they gave **no measurable gain** over the set above,
and with default settings they overfitted (e.g. on diabetes: ExtraTrees training R² 0.96 vs held-out 0.46). Adding
models that don't help only slows runs and makes it more likely that one "wins" by luck. LightGBM is still used
*outside* the app, as an independent reference in the evaluation harness.

**Why a deep-learning model at all, and why only on GPU?** Standard deep networks (MLPs) usually lose to tree models
on business tables. Pretrained foundation models like TabICL are the exception, but they need a GPU to run in
reasonable time. So TabICL competes only when a GPU backend is running. On CPU it is listed as skipped ("GPU not
available"). If it wins but the app can't load it on CPU, the best CPU model is used and the page says so.

### 5.2 Special handling that makes the models generalise

| Situation | What Horizon does | Why |
|---|---|---|
| A rare outcome (under 30%, e.g. 4% late deliveries) | Class weights, and ranking by macro-F1 | Otherwise a model "wins" by always predicting the common outcome. The benchmark showed a forest with good ranking ability (AUC 0.79) scoring the same as the simple guess on plain accuracy. |
| Numbers with a few huge values (skew > 1, e.g. shipping cost) | Tree models learn on a log scale, and models are ranked by typical error (MAE) | R² on such data swings wildly between test folds (e.g. 0.88 vs 0.06), so MAE gives a steadier, fairer ranking |
| Near-ties | The simplest tied model is used | Differences within the normal spread are noise, and simpler models behave more predictably on new data |
| Formulas hidden in the data | The leakage guard, including the ratio/product check | Otherwise the model "predicts" by re-computing a formula, and its score is fake |

### 5.3 The forecasting models

**AutoETS, AutoARIMA and AutoTheta** (StatsForecast), with the winner picked on a held-out recent period.

- Business series are short, usually 12–48 months. Classical models are designed for exactly that, while deep
  forecasters need far more history.
- Each family suits a different shape of series:
  - ETS fits trend and seasonality smoothly;
  - ARIMA captures autocorrelation;
  - Theta is a strong, simple benchmark that often wins forecasting competitions.
- All three produce real prediction intervals, which give the 80% and 95% bands, and they are fast and deterministic.

### 5.4 Prediction ranges: conformal prediction

Ranges use **cross-conformal prediction**, aiming for 90% coverage:

- The app measures how wrong the model was on held-out rows.
- It sets the range wide enough to cover 90% of those errors.
- For numbers with a few huge values, the range is worked out on the log scale, so it widens with the size of the
  estimate. The lower end is never below 0.

It was chosen because it **makes no assumptions about the data's distribution** and works the same way with any of the
models. The app then *measures* the real hit rate on unseen rows and shows that figure (e.g. "held for 91% of unseen
rows"), rather than a promise.

### 5.5 The language model

Gemini is the default because its free tier is enough for development and demos, and its function-calling suits the
read-only tool design. The provider is swappable (Claude, OpenAI, Ollama), and the vendor is never hard-coded. The
language model **never computes numbers**. It only chooses which stored results to read and explains them in plain
language.

---

## 6. How well it works: evaluation on real datasets

An offline evaluation harness (`evaluation/` on the `model-generalisation` branch) runs the app's *own* prediction
pipeline on 16 public datasets covering every niche plus standard benchmarks.

- It keeps a separate 20% of each dataset that the app never sees (the *outer holdout*), so the results can't flatter
  the app's own tests.
- *Score* is the app's held-out metric: R² for numbers, macro-F1 for categories.
- *Gain* is the improvement over the simple guess. For numbers with a few huge values, gain is 1 − MAE ÷ the simple
  guess's MAE.

This table is the **baseline**: the engine as it is now, before the generalisation experiments. Rows marked * were
sampled to 10,000.

| Dataset | Niche | Task | Best model | Score ± std | Gain (outer) | Range coverage |
|---|---|---|---|---|---|---|
| Bike sharing | Delivery/logistics | Number | Gradient boosting | 0.944 ± 0.004 | 0.759 | 0.86 |
| NYC taxi | Delivery/logistics | Number | Gradient boosting | 0.652 ± 0.046 | 0.584 | 0.89 |
| House sales | Sales/retail | Number | Gradient boosting | 0.856 ± 0.014 | 0.675 | 0.88 |
| Diamonds | Sales/retail | Number | Gradient boosting | 0.974 ± 0.003 | 0.904 | 0.91 |
| California housing | Sales/retail | Number | CatBoost | 0.833 ± 0.006 | 0.816 | 0.90 |
| Online retail | Sales/retail | Number | Random forest | 0.041 ± 0.043 | 0.117 | 0.89 |
| Supply chain cost | Supply chain | Number | Random forest | 0.299 ± 0.352 | 0.899 | 0.93 |
| Supply chain late | Supply chain | Category | Gradient boosting | 0.575 ± 0.017 | 0.066 | 0.89 |
| Adult income | HR | Category | Random forest | 0.777 ± 0.010 | 0.341 | 0.90 |
| HR attrition | HR | Category | Random forest | 0.681 ± 0.034 | 0.293 | 0.91 |
| Credit default | Finance | Category | Random forest | 0.706 ± 0.008 | 0.278 | 0.91 |
| German credit | Finance | Category | Linear | 0.694 ± 0.050 | 0.229 | 0.92 |
| Bank marketing | Marketing | Category | Random forest | 0.747 ± 0.017 | 0.300 | 0.91 |
| Telco churn | Marketing | Category | Random forest | 0.734 ± 0.012 | 0.312 | 0.90 |
| Hospital readmission | Healthcare | Category | Gradient boosting | 0.522 ± 0.014 | 0.058 | 0.90 |
| Breast cancer | Healthcare | Category | Linear | 0.981 ± 0.014 | 0.575 | 0.96 |

**What this shows:**

- **All 16 datasets ran without errors.** The median gain over the simple guess is 0.327, the same on the app's own
  tests and on the untouched outer 20%. So the app's reported scores are not optimistic.
- **The 90% ranges really cover about 90%** of unseen rows: from 0.86 to 0.96, with most between 0.88 and 0.92.
- **Different data gets different winners.** Linear wins on small, clean data, random forest on noisy tabular
  business data, gradient boosting on larger non-linear data, and CatBoost on California housing. That supports
  comparing several models instead of using one fixed model.
- **The honesty flags fire correctly:**
  - Hospital readmission is flagged **weak**: there is little signal, a known property of that dataset.
  - Diamonds and Breast cancer are flagged **suspiciously good**: they are near-perfect benchmark sets.
  - Online retail has a very low R² but a positive MAE gain, which matches its heavy-tailed sales values.
- **Insight checks on data with a known answer** (synthetic datasets where the true drivers are planted): 9 checks pass.
  3 known gaps are recorded as expected failures and are being fixed in the generalisation work:
  1. a suggested change can pair a real driver with a noise column;
  2. on a pure-noise target, the driver chart still names one column;
  3. on a short series, the forecast can pick a non-seasonal model over a seasonal one.

**Next step** (the generalisation plan, `docs/superpowers/plans/2026-11-01-model-generalisation.md`): each change to
the models is run as an experiment against this baseline. It is kept only if it improves the median outer gain without
hurting any dataset, ranges stay at 85–95% coverage, and the honesty flags don't get weaker. Rejected experiments are
recorded too, as negative results for the report.

---

## 7. Security and privacy summary

- Passwords are hashed with argon2. A short-lived access token is held in memory, and the refresh token rotates and is
  kept in an httpOnly, SameSite cookie. Logins are rate-limited and accounts lock after repeated failures.
- Every data request checks that the data belongs to the signed-in user; anything else returns "not found".
- Uploads are checked by extension, content and size, and stored encrypted (Fernet) under generated names in
  per-user folders.
- Secrets live only in `.env`, which is never committed. Logs never contain secrets, tokens or dataset contents.
- Logins, failed logins, uploads and deletions are written to an audit log. Settings lets you delete all your data or
  your whole account.
- The AI only ever receives aggregates and column names, never raw rows.
