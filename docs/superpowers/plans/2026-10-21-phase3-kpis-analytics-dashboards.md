# Phase 3 — KPI Engine, Descriptive Analytics, Chart Engine & Dashboards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Runs can compute niche KPIs (with evidence or an explicit "not available" reason) and descriptive analytics (distributions, correlations, segments, trends, top/bottom), each rendered through a backend-chosen chart spec in new KPIs and Analytics result tabs, plus a KPI strip on the Overview and Dashboard.

**Architecture:** New backend packages `app/kpis/` (safe formula language, KPI templates, engine, stage) and `app/pipeline/analytics/` (one module per feature), plus `app/charts/` (chart recommendation → typed `ChartSpec`). The executor runs only the stages for the run's selected features. Frontend adds `KpiCard`, `ChartRenderer` (one renderer per chart type, Recharts) and two tabs.

**Tech Stack:** unchanged (Recharts; Python `ast` for formula parsing — no `eval`).

**Spec:** `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md` §6.4, §6.5, §8.2, §8.3, §8.4, §12. Obey `CLAUDE.md`.

## Global Constraints

- **No hallucinated numbers.** Every KPI value records `{value, formula, columns_used, row_count}`. A KPI whose required roles are not all mapped returns `{status: "unavailable", reason: "missing <role>[, <role>]"}`. Never estimate.
- **Multi roles** (`cost`, `latitude`, `longitude`, `city`): a formula referencing one is computed only when exactly one column holds it; otherwise `unavailable` with reason `"ambiguous: N <role> columns (a, b, …) — keep one in roles review"`. Lat/long are never auto-paired.
- **Time axis:** role `date`, else the first present of `ship_date, pickup_date, delivery_date, hire_date, admission_date, discharge_date, due_date`. Period granularity: span ≤ 90 days → week, ≤ 3 years → month, else quarter. Delta = last period vs previous period; `last_period_partial: true` when the last period's covered days < 80% of the period length. Sparkline = last ≤ 12 periods.
- **Formula language** parsed with `ast.parse(mode="eval")` and a node whitelist; aggregates `sum, mean, median, min, max, count, count_distinct, share`; optional row filter `where=<condition>` keyword; arithmetic `+ - * /` between aggregates and inside aggregates; comparisons `== != < <= > >=`; `and/or/not`; string/number/bool literals; names = role ids. Division by zero → KPI `unavailable` reason `"not computable: division by zero"`.
- **Feature ids** unchanged; this phase sets `available=True` for `kpis, distributions, correlations, segments, trends, top_bottom`. Executor runs `cleaning` and `quality` always, then only selected feature stages, in order `kpis, distributions, correlations, segments, trends, top_bottom`. `RunOut.stages` lists only the stages this run executes.
- **Privacy:** payloads are aggregates only. The single exception: scatter specs may include ≤ 500 sampled points and set `contains_points: true` (Phase 5 chat tools must skip such specs).
- **ChartSpec** (JSON): `{id, type, title, subtitle?, x?, y?, series: [{key, label}], data: [...], unit?, annotations?: [...], contains_points?: bool}`; `type` ∈ `kpi | line | area | bar | hbar | stacked_bar | donut | histogram | box | scatter | heatmap`.
- Chart choice rules (spec §8.2): metric over time → line (area when one series); metric by category ≤ 12 → hbar sorted desc; > 12 → top 10 + "Other" hbar; part-to-whole ≤ 6 → donut; numeric distribution → histogram + box; two numerics → scatter (+ trend line annotation); correlation matrix → heatmap; category × category → stacked_bar.
- **Units** ∈ `currency, percent, count, hours, days, km, kg, score, ratio, none`; KPI `direction` ∈ `higher_is_better, lower_is_better, neutral`; optional `target` (number) gives status `on_track | off_track`.
- Theme tokens only in the frontend; status/delta colours success/danger/muted; charts via the existing CSS-variable colour helper; no raw hex in components.

## Review Focus

1. **KPI over a multi role with several holders** (e.g. supply-chain `cost` on `unit_cost` + `shipping_cost`) → `unavailable` "ambiguous …", never a summed number. → Task 2 test `test_kpi_ambiguous_multi_role`.
2. **Dataset with no date columns** → time-based KPI fields (`delta`, `sparkline`) absent, value still computed; trends feature disabled in checklist. → Task 2 test `test_kpi_without_time_axis`, Task 3 test `test_trends_requires_time_axis`.
3. **Malicious/invalid formula in a template** (`__import__`, attribute access, lambda, subscripts) → rejected at template load with a clear error naming the KPI. → Task 1 test `test_formula_rejects_unsafe_nodes`.
4. **Very high-cardinality dimension** (e.g. 5,000 product ids as categorical) in segments/top_bottom → top 10 + "Other", payload size bounded (< 200 KB per run). → Task 3 test `test_segments_cardinality_capped`.
5. **Last period partial** (data ends mid-month) → delta flagged `last_period_partial`, UI shows "partial period" instead of a misleading drop. → Task 2 test `test_partial_last_period_flagged`, Task 5 test.

---

### Task 1: Safe formula language

**Files:** Create `backend/app/kpis/__init__.py`, `backend/app/kpis/formula.py`; Test `backend/tests/kpis/test_formula.py`

**Interfaces:**
- Produces: `parse_formula(text: str) -> Formula` (raises `FormulaError(message)`); `Formula.roles: frozenset[str]`; `evaluate(formula: Formula, df: pd.DataFrame, role_columns: dict[str, str]) -> float` (role id → column name; raises `FormulaError("division by zero")`, `FormulaError("missing role <r>")`). Aggregates: `sum(x)`, `mean(x)`, `median(x)`, `min(x)`, `max(x)`, `count()`/`count(x)` (non-null), `count_distinct(x)`, `share(cond)` (fraction of rows where cond is true, 0–1). Every aggregate accepts `where=cond`. NaN rows are excluded from aggregates (not treated as 0).
- [ ] **Step 1: Write failing tests:**

```python
def test_sum_and_arithmetic(): assert evaluate(parse_formula("sum(revenue) - sum(cost)"), df, rc) == 70.0
def test_where_filter(): assert evaluate(parse_formula('count(where=status == "Delivered")'), df, rc) == 3
def test_row_level_inside_aggregate(): assert evaluate(parse_formula("mean(delivery_time - promised_time)"), df, rc) == pytest.approx(0.5)
def test_share(): assert evaluate(parse_formula("share(delivery_time <= promised_time)"), df, rc) == pytest.approx(0.75)
def test_roles_extracted(): assert parse_formula("sum(revenue)/count_distinct(customer_id)").roles == {"revenue", "customer_id"}
@pytest.mark.parametrize("bad", ["__import__('os')", "revenue.sum()", "revenue[0]", "lambda: 1", "sum(revenue) if 1 else 0", "open('x')", "unknownfn(revenue)"])
def test_formula_rejects_unsafe_nodes(bad): pytest.raises(FormulaError, parse_formula, bad)
def test_division_by_zero(): pytest.raises(FormulaError, evaluate, parse_formula("sum(revenue)/count(where=status == 'none')"), df, rc)
def test_nan_excluded(): ...  # mean over [1, NaN, 3] == 2.0
```
- [ ] **Step 2:** `docker compose run --rm backend pytest tests/kpis -v` → FAIL. **Step 3:** implement (whitelist: Expression, BinOp(Add/Sub/Mult/Div), UnaryOp(USub/Not), BoolOp, Compare, Call (whitelisted names only, keyword `where` only), Name, Constant). **Step 4:** PASS + full suite. **Step 5:** commit `feat: safe KPI formula language`.

---

### Task 2: KPI templates, engine, and `kpis` stage

**Files:** Create `backend/app/kpis/{templates.py,engine.py,timeaxis.py,stage.py}`; Modify `backend/app/niches/templates/*.yaml` (add `kpis:` lists), `backend/app/pipeline/__init__.py` (register), `backend/app/runs/{features.py,executor.py,service.py}` (feature availability; run only selected stages; `RunOut.stages` filtered); Test `backend/tests/kpis/{test_templates,test_engine,test_timeaxis,test_stage}.py`, `backend/tests/runs/test_stage_selection.py`

**Interfaces:**
- YAML KPI entry: `{id, label, description, formula, unit, direction, target?, group_by?: <role>}`. `load_kpis(niches: list[str]) -> list[KpiDef]` — union across selected niches + `other` (dedupe by id, primary niche wins); validates every formula parses and every referenced role exists in `ROLES` (raise naming the KPI).
- Each niche gets 6–10 KPIs; examples (write all): sales_retail — total revenue, gross profit `sum(revenue)-sum(cost)`, gross margin %, average order value `sum(revenue)/count_distinct(order_id)`, units sold, unique customers, revenue per customer, discount rate; delivery_logistics — on-time delivery rate `share(delivery_time <= promised_time)*100`, average delivery time, average delay, late delivery rate `share(late_flag)*100`, cost per km `sum(cost)/sum(distance)`, avg emissions per delivery, return rate; supply_chain — stockout rate `share(stockout_flag)*100`, average lead time, average defect rate, inventory below reorder point % `share(inventory_level < reorder_point)*100`, average inventory level, backorder units, on-time rate; hr_employee — headcount `count_distinct(employee_id)`, attrition rate, average salary, average tenure, average performance, overtime hours; finance — total revenue, total cost, net profit, profit margin, average transaction value, transaction count; marketing — spend, impressions, clicks, CTR `sum(clicks)/sum(impressions)*100`, conversions, conversion rate, cost per conversion, ROAS `sum(revenue)/sum(cost)`; healthcare_ops — admissions `count()`, average length of stay, readmission rate, average wait time, average satisfaction, average treatment cost; other — row count, plus no role-specific KPIs.
- `timeaxis.py`: `pick_time_column(columns: dict) -> str | None` (order per Global Constraints); `period_series(df, time_col, formula, role_columns) -> {granularity, periods: [{label, value}], delta, delta_pct, last_period_partial}`.
- `engine.py`: `compute_kpis(df, columns, niches) -> list[dict]` → each `{id, label, description, unit, direction, status: "ok"|"unavailable", value?, formula, columns_used?, row_count?, reason?, delta?, delta_pct?, sparkline?: [numbers], period_labels?, granularity?, last_period_partial?, target?, target_status?, group?: {by, items: [{label, value}] top 10}}`. Missing roles → `unavailable` `"missing <role>"`; multi-role ambiguity → `unavailable` per Global Constraints; FormulaError → `unavailable` `"not computable: <message>"`.
- `stage.py`: `kpis_stage(df, ctx) -> StageResult` payload `{"kpis": [...], "time_column": str|null, "granularity": str|null}`; no `df` returned.
- Executor/service: `PIPELINE` entries gain a `feature` field (`None` for always-run cleaning/quality); executor runs an entry iff `feature is None or feature in run.features`; `RunOut.stages` uses the same filter.
- [ ] **Step 1: Write failing tests:** every YAML loads and validates; `test_kpi_unavailable_missing_role`; `test_kpi_ambiguous_multi_role`; `test_kpi_without_time_axis`; `test_partial_last_period_flagged`; `test_granularity_rules` (60 days → week, 400 days → month, 5 years → quarter); `test_on_time_rate_on_logistics_sample` (exact value recomputed in the test with pandas from `samples/delivery_logistics.csv` after cleaning); `test_target_status`; `test_kpi_payload_has_no_raw_values`; `test_only_selected_stages_run` (features `["kpis"]` → stages cleaning, quality, kpis only; `RunOut.stages` same).
- [ ] **Step 2:** run → FAIL. **Step 3:** implement; set `available=True` for `kpis`. **Step 4:** full suite → PASS. **Step 5:** commit `feat: niche KPI templates, KPI engine and stage`.

---

### Task 3: Chart engine + descriptive analytics stages

**Files:** Create `backend/app/charts/{__init__,spec.py,recommend.py}`, `backend/app/pipeline/analytics/{__init__,distributions,correlations,segments,trends,top_bottom}.py`; Modify `backend/app/pipeline/__init__.py`, `backend/app/runs/features.py`; Test `backend/tests/charts/test_recommend.py`, `backend/tests/pipeline/analytics/test_*.py`

**Interfaces:**
- `spec.py`: `ChartSpec` (TypedDict/dataclass → dict) per Global Constraints; `make_spec(...)`.
- `recommend.py`: `chart_for_time_series(...)`, `chart_for_category_metric(labels, values, ...)` (≤12 hbar sorted; >12 top 10 + Other), `chart_for_part_to_whole(...)` (≤6 donut else hbar), `chart_for_distribution(series)` → `[histogram, box]` (Freedman–Diaconis bins capped 10–40), `chart_for_two_numeric(x, y)` (scatter ≤ 500 sampled points, seed 0, `contains_points: true`, linear-fit annotation), `chart_for_matrix(...)` → heatmap, `chart_for_cat_cat(...)` → stacked_bar.
- Stages (each `(df, ctx) -> StageResult` payload `{"charts": [ChartSpec], "summary": {...}}`):
  - `distributions`: every `measure`/numeric kpi_role column (max 12, by role first then variance) → histogram + box; summary per column `{mean, median, std, min, max, skew}`.
  - `correlations`: Pearson over numeric non-id columns (max 15), heatmap + top 5 strongest pairs (|r| ≥ 0.3) each as scatter; summary pairs list.
  - `segments`: for each dimension (max 6, cardinality 2–50 preferred) × primary measure (revenue role → else first money role → else first measure): aggregated metric by segment (sum for money/quantity groups, mean otherwise) → hbar or donut; cardinality > 12 → top 10 + Other.
  - `trends`: requires time axis (same picker as KPIs); up to 6 measures aggregated per period (sum for money/quantity groups, mean otherwise) → line/area; seasonality summary (month-of-year index when ≥ 2 years of data, else omitted).
  - `top_bottom`: for up to 4 dimensions, top 10 and bottom 10 categories by primary measure → two hbar charts each.
- Features: set `available=True` for `distributions, correlations, segments, trends, top_bottom`; `trends` keeps `requires has_datetime`.
- [ ] **Step 1: Write failing tests:** chart-rule table tests (each §8.2 row); `test_segments_cardinality_capped` (5,000-category column → 11 bars, payload < 200 KB); `test_trends_requires_time_axis`; `test_correlation_ignores_ids`; `test_scatter_points_capped_and_flagged`; `test_payloads_no_raw_values_except_flagged_scatter`; aggregation rule (sum vs mean by role group).
- [ ] **Step 2:** FAIL. **Step 3:** implement (vectorised; groupby). **Step 4:** full suite + an inline-executor run on `test-data/supply_chain_orders.csv`-like fixture with all features → `done`, total results payload < 1 MB. **Step 5:** commit `feat: chart engine and descriptive analytics stages`.

---

### Task 4: Frontend — chart renderer and KPI cards

**Files:** Create `frontend/src/components/charts/{ChartRenderer,ChartCard,LineAreaChart,BarChart,DonutChart,HistogramChart,BoxPlot,ScatterChart,Heatmap,StackedBarChart,exportChart}.tsx`, `frontend/src/components/kpis/{KpiCard,Sparkline,KpiGrid}.tsx`, `frontend/src/lib/{charts,kpis,format}.ts`; Test `frontend/src/components/charts/*.test.tsx`, `frontend/src/components/kpis/*.test.tsx`

**Interfaces:**
- `ChartRenderer({ spec })` switches on `spec.type`; unknown type → small "Chart type not supported" card (never crash). `ChartCard({ spec, children })`: title, subtitle, unit, overflow menu with "Download PNG" (SVG → canvas) and "Download CSV" (spec.data), Mixpanel-style card.
- `format.ts`: `formatValue(value, unit)` (currency with 2 dp and thousands; percent 1 dp + "%"; hours/days/km/kg suffixed; count integer with separators).
- `KpiCard({ kpi })`: label, value (formatted), delta arrow ▲/▼ coloured by `direction` (good = success, bad = danger, neutral = muted) with `delta_pct`, "partial period" chip when `last_period_partial`, `Sparkline`, target status dot, info tooltip "How it's calculated" showing formula + columns used + row count. Unavailable → muted card with reason and, for ambiguity/missing reasons, a link "Review roles" to `/datasets/:id/roles`.
- `KpiGrid({ kpis })`: available first, then unavailable (collapsible "N KPIs not available").
- [ ] Tests: each chart type renders from a fixture spec; export CSV content; formatValue table; KpiCard good/bad delta colours for both directions, partial-period chip, unavailable card with reason + link, tooltip content. Then implement; vitest + tsc pass; commit `feat: chart renderer and KPI cards`.

---

### Task 5: Frontend — KPIs and Analytics tabs, Overview KPI strip, checklist update, E2E

**Files:** Modify `frontend/src/components/results/ResultsTabs.tsx`, `Overview.tsx`, `frontend/src/pages/{AnalyzePage,DashboardPage}.tsx`, `frontend/src/lib/{runs,results}.ts`, `e2e/tests/flow.spec.ts`; Create `frontend/src/components/results/{KpisTab,AnalyticsTab}.tsx`; Test `KpisTab.test.tsx`, `AnalyticsTab.test.tsx`

**Interfaces:**
- Tabs order: Overview | KPIs | Analytics | Data Quality | Cleaning Report; KPIs/Analytics tabs appear only when the run selected those features (and show "This run didn't include …, run again with it" otherwise when reached by URL).
- `KpisTab`: `KpiGrid` + period info ("Monthly, based on order_date") + group-by breakdown charts for KPIs with `group`.
- `AnalyticsTab`: section per feature (Trends, Segments, Top & bottom, Distributions, Correlations) each a responsive 2-column grid of `ChartCard`s; section nav chips; empty/omitted features hidden; summary text from payload where useful (e.g. strongest correlations).
- Overview: when KPIs exist, a top strip of the 4 most important available KPIs (template order) above the score card; "View all KPIs →".
- AnalyzePage: newly available features selectable; trends disabled reason when no date.
- E2E: run with all available features on `samples/delivery_logistics.csv` → KPIs tab shows ≥ 3 KPI cards with values; Analytics shows ≥ 1 chart per selected feature; Overview KPI strip visible.
- [ ] Tests, implement, vitest + tsc + E2E (rebuilt stack) pass; take screenshots of KPIs and Analytics tabs for `test-data/supply_chain_orders.csv` (niches Supply Chain + Sales/Retail) into `.superpowers/`; commit `feat: KPIs and analytics tabs`.

---

### Task 6: Docs

**Files:** Modify `CLAUDE.md` (Status → Phase 3 complete; next Phase 4), `README.md` (feature list).
- [ ] Update and commit `docs: phase 3 status`.
