# Phase 1b — Multi-niche Datasets & Richer Column Understanding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Datasets can belong to 1–3 niches; the profiler recognises far more columns (≈75 roles, multi-column roles), and every column gets a visible `usage` so nothing important looks discarded.

**Architecture:** Extends Phase 1 modules in place: `app/niches/roles.py` (vocabulary + `multi` flag), `app/niches/registry.py` (multi-niche synonym merge), YAML templates, `app/pipeline/roles.py` (multi-role assignment), `app/pipeline/profile.py` + `app/datasets/models.py::effective_columns` (usage), dataset model/API/migration (`niches` array), and the frontend upload + roles review pages.

**Tech Stack:** unchanged from Phase 1.

**Spec:** `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md` §6.1 and §12 (amendment). Obey `CLAUDE.md`.

## Global Constraints

- Niches per dataset: 1–3 distinct ids from `sales_retail, delivery_logistics, hr_employee, finance, marketing, healthcare_ops, other`; first = primary. Error `invalid_niches` (400) otherwise.
- Role confidence threshold stays 0.6; forward containment 0.7, exact 0.9, reverse containment 0.45, plausibility ±(0.1/−0.3) — unchanged.
- Multi roles exactly: `cost`, `latitude`, `longitude`, `city`. All others one column per role (existing override auto-unmap rule applies to non-multi roles only).
- `usage` values exactly: `kpi_role | measure | dimension | flag | time | excluded`; computed from *effective* role + type (role set → `kpi_role`; else numeric → `measure`, categorical → `dimension`, boolean → `flag`, datetime → `time`, id/text → `excluded`).
- Role/type mismatch override still rejected (`role_type_mismatch`).
- No raw hex in components; theme tokens only.

## Review Focus

1. **Existing datasets after migration** — rows created with single `niche` must load with `niches=[niche]`. → Task 2 migration test `test_migration_backfills_niches`.
2. **Same synonym in two selected niches mapping to different roles** — deterministic: primary niche wins. → Task 1 test `test_primary_niche_wins_synonym_conflict`.
3. **Multi role + override** — assigning `cost` to a third column must not unmap the other two. → Task 2 test `test_multi_role_override_keeps_other_holders`.
4. **Real 63-column logistics header set** — ≥ 35 columns get roles, no column lacks `usage`. → Task 1 test `test_user_logistics_columns_coverage`.
5. **Old clients sending single `niche` form field** — still accepted as `niches=[niche]`. → Task 2 test `test_legacy_single_niche_field_accepted`.

---

### Task 1: Role vocabulary, multi roles, multi-niche synonyms, column usage (backend pipeline)

**Files:**
- Modify: `backend/app/niches/roles.py`, `backend/app/niches/registry.py`, `backend/app/niches/templates/*.yaml`, `backend/app/pipeline/roles.py`, `backend/app/pipeline/profile.py`
- Create: `backend/app/pipeline/usage.py`, `backend/tests/fixtures/logistics_63_columns.txt`
- Test: `backend/tests/niches/test_registry.py`, `backend/tests/pipeline/test_roles.py`, `backend/tests/pipeline/test_usage.py`, `backend/tests/pipeline/test_real_headers.py`

**Interfaces:**
- Produces:
  - `RoleSpec(expected_type, non_negative=False, multi=False, group: str)`; `group` ∈ `time, money, quantity, location, people, operations, marketing, health, identity, category, flag` (used by the UI to group the role dropdown). `ROLES` gains these roles (keep all 28 existing):
    - datetime: `pickup_date, delivery_date, ship_date, hire_date, admission_date, discharge_date, due_date`
    - numeric non-negative: `weight, delay, stops, emissions, wait_time, satisfaction, utilization, experience, overtime, performance_score, impressions, clicks, conversions, leads`
    - numeric signed: `latitude (multi), longitude (multi), margin, balance`
    - categorical: `vehicle_type, carrier, weather, traffic, priority, city (multi), country, warehouse, route, job_role, education, transaction_type, payment_method, segment, shift`
    - id: `driver_id, vehicle_id, product_id, account_id, doctor_id, transaction_id`
    - boolean: `late_flag, return_flag, attrition_flag, churn_flag, readmitted_flag, holiday_flag`
    - `cost` becomes `multi=True`.
  - `load_synonyms(niches: list[str]) -> dict[str, list[str]]` — union of selected niche YAMLs + `other.yaml`; when the same normalised synonym appears under different roles, the role from the earliest niche in the list wins (`other` last). Raises `AppError("invalid_niches", 400)` for empty list, > 3, duplicates, or unknown ids. Keep a thin `load_synonyms(niche: str)` compatibility path only if existing callers need it — prefer updating callers.
  - `detect_roles(...)` — unchanged signature; for `multi` roles every column ≥ 0.6 gets the role; non-multi unchanged (single highest).
  - `column_usage(type_: str, role: str | None) -> str` in `pipeline/usage.py` (rules in Global Constraints).
  - `profile_dataframe(df, niches: list[str]) -> dict` — each column gains `"usage"`.
- YAML synonym additions must make the fixture headers map as asserted below (add realistic synonyms per niche; also fix: `order_value`→revenue, `expected_time_hours`/`expected_delivery`→promised_time, `delivery_partner`→carrier, `weather_condition`→weather, `traffic_level`→traffic, `carbon_emission_kg`→emissions, `traffic_delay_minutes`→delay, `number_of_stops`→stops, `package_weight_kg`→weight, `customer_satisfaction_score`→satisfaction, `vehicle_capacity_utilization`→utilization, `late_delivery_penalty`/`fuel_cost`→cost, `*_latitude`/`*_longitude`→latitude/longitude, `source_city`/`destination_city`→city, `warehouse_location`→warehouse, `route_type`→route, `delivery_priority`→priority, `delivery_shift`→shift, `driver_experience_years`→experience, `delayed`→late_flag, `return_requested`→return_flag, `holiday_season`→holiday_flag, `profit_margin`→margin, `customer_type`→segment).

- [ ] **Step 1:** Create `tests/fixtures/logistics_63_columns.txt` (one name per line): `region, delayed, fuel_cost, order_day, net_profit, order_date, order_year, route_type, delivery_id, distance_km, order_month, order_value, pickup_date, source_city, package_type, vehicle_type, customer_type, delivery_cost, delivery_date, delivery_mode, driver_rating, order_quarter, profit_margin, traffic_level, delivery_shift, holiday_season, delivery_rating, delivery_status, number_of_stops, region_latitude, source_latitude, delivery_partner, destination_city, driver_age_group, operational_zone, region_longitude, return_requested, source_longitude, weekend_delivery, delivery_priority, maintenance_score, package_weight_kg, weather_condition, carbon_emission_kg, road_quality_index, rush_hour_delivery, warehouse_latitude, warehouse_location, delivery_time_hours, expected_time_hours, warehouse_longitude, destination_latitude, accident_history_flag, destination_longitude, late_delivery_penalty, traffic_delay_minutes, gps_route_deviation_km, weather_severity_score, driver_daily_deliveries, driver_experience_years, customer_satisfaction_score, vehicle_capacity_utilization, warehouse_to_customer_distance`.
- [ ] **Step 2: Write failing tests:**

```python
def test_user_logistics_columns_coverage():
    df = synth_frame_from_names(read_fixture_lines("logistics_63_columns.txt"), rows=300, seed=1)
    # helper: *_date→dates; delayed/holiday_season/return_requested/weekend_delivery/rush_hour_delivery/accident_history_flag→bool;
    # delivery_id→"DLV-<n>"; region/city/type/mode/status/level/shift/partner/condition/location/zone/priority/group/day/month/quarter→categorical strings;
    # everything else→non-negative floats (latitude/longitude→signed floats in range)
    prof = profile_dataframe(df, ["delivery_logistics"])
    cols = prof["columns"]
    mapped = {c: v["role"] for c, v in cols.items() if v["role"]}
    assert len(mapped) >= 35
    assert all(v["usage"] in {"kpi_role","measure","dimension","flag","time","excluded"} for v in cols.values())
    for col, role in {"order_date":"date","pickup_date":"pickup_date","delivery_date":"delivery_date",
                      "expected_time_hours":"promised_time","delivery_time_hours":"delivery_time","order_value":"revenue",
                      "fuel_cost":"cost","delivery_cost":"cost","late_delivery_penalty":"cost","package_weight_kg":"weight",
                      "source_latitude":"latitude","destination_longitude":"longitude","traffic_delay_minutes":"delay",
                      "number_of_stops":"stops","delivery_partner":"carrier","weather_condition":"weather","delayed":"late_flag",
                      "customer_satisfaction_score":"satisfaction","source_city":"city","destination_city":"city"}.items():
        assert mapped.get(col) == role, col

def test_primary_niche_wins_synonym_conflict(tmp_templates): ...
    # two niches define synonym "amount" under different roles; load_synonyms([a, b]) maps it to a's role; ([b, a]) to b's

@pytest.mark.parametrize("bad", [[], ["finance"]*2, ["a","b","c","d"], ["nope"]])
def test_invalid_niches(bad): assert_app_error(lambda: load_synonyms(bad), "invalid_niches")

@pytest.mark.parametrize("type_,role,usage", [("numeric",None,"measure"),("categorical",None,"dimension"),
    ("boolean",None,"flag"),("datetime",None,"time"),("id",None,"excluded"),("text",None,"excluded"),("numeric","cost","kpi_role")])
def test_column_usage(type_, role, usage): assert column_usage(type_, role) == usage

def test_multi_role_assigns_all_confident_columns():  # fuel_cost + delivery_cost both → cost
def test_non_multi_role_still_single():                # two revenue-like columns → only best gets revenue
```

- [ ] **Step 3:** Run `docker compose run --rm backend pytest tests/niches tests/pipeline -v` → FAIL.
- [ ] **Step 4:** Implement; update existing tests/callers for `load_synonyms(list)` and `profile_dataframe(df, list)`; regenerate nothing in `samples/` (sample tests must still pass with `[niche]`).
- [ ] **Step 5:** Run full backend suite → PASS.
- [ ] **Step 6:** Commit `feat: richer role vocabulary, multi roles, multi-niche synonyms, column usage`.

---

### Task 2: Multi-niche dataset model, API, migration, multi-role overrides

**Files:**
- Modify: `backend/app/datasets/{models,schemas,service,router}.py`
- Create: `backend/alembic/versions/0003_dataset_niches.py`
- Test: `backend/tests/datasets/test_datasets_api.py`, `backend/tests/datasets/test_migration_niches.py`

**Interfaces:**
- Consumes: Task 1 `load_synonyms(list)`, `profile_dataframe(df, list)`, `column_usage`, `ROLES[...].multi`.
- Produces:
  - `Dataset.niches: list[str]` (Postgres `TEXT[]`, non-null); `niche` column removed. Migration 0003: add `niches`, backfill `ARRAY[niche]`, set NOT NULL, drop `niche`; downgrade restores `niche = niches[1]`.
  - `POST /api/datasets` accepts form field `niches` repeated (`niches=a&niches=b`); legacy single `niche` field accepted as `[niche]`; neither → 400 `invalid_niches`.
  - `DatasetOut.niches: list[str]` (replaces `niche`).
  - `effective_columns` sets `usage` from the effective role via `column_usage`.
  - Overrides: assigning a non-multi role unmaps other holders (existing); assigning a multi role leaves other holders untouched.

- [ ] **Step 1: Write failing tests:** `test_upload_multiple_niches` (two niches → `niches` echoed in order, profile uses merged synonyms: a finance-only synonym column in a logistics+finance upload gets its finance role); `test_legacy_single_niche_field_accepted`; `test_invalid_niches_rejected` (4 niches → 400 `invalid_niches`); `test_multi_role_override_keeps_other_holders`; `test_effective_usage_follows_override` (unmapping a role → column usage becomes `measure`); `test_migration_backfills_niches` (alembic downgrade to 0002, insert a dataset row with `niche='finance'`, upgrade head → `niches == ['finance']`).
- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/datasets -v` → FAIL.
- [ ] **Step 3:** Implement; `alembic check` shows no drift.
- [ ] **Step 4:** Full backend suite → PASS.
- [ ] **Step 5:** Commit `feat: multi-niche datasets and multi-role overrides`.

---

### Task 3: Frontend — multi-niche picker, usage-grouped roles review, grouped role dropdown

**Files:**
- Modify: `frontend/src/components/NicheCards.tsx`, `frontend/src/components/RoleTable.tsx`, `frontend/src/pages/{NewAnalysisPage,RolesReviewPage,DatasetsPage}.tsx`, `frontend/src/lib/datasets.ts`, `e2e/tests/phase1.spec.ts`
- Create: `frontend/src/lib/roles.ts`
- Test: `frontend/src/components/NicheCards.test.tsx`, `frontend/src/components/RoleTable.test.tsx`

**Interfaces:**
- Consumes: Task 2 API (`niches` array, `usage` per column).
- Produces:
  - `roles.ts`: `ROLE_GROUPS: { group: string; label: string; roles: { id: string; label: string; type: string; multi: boolean }[] }[]` mirroring backend `ROLES` (ids, expected type, multi, group) — the dropdown uses `<optgroup>` per group and only lists roles whose `type` matches the column's type (plus "— No role —"), so type-mismatch errors can't be triggered from the UI.
  - `NicheCards({ value: string[], onChange(next: string[]) })` — multi-select up to 3 (cards are checkboxes, `aria-checked`); 4th selection blocked with inline hint "Pick up to 3 niches"; first selected shows a "Primary" badge; deselecting the primary promotes the next.
  - `uploadDataset(file, niches: string[], onProgress?)` sends repeated `niches` fields.
  - `RolesReviewPage`: summary strip with counts per usage ("12 KPI roles · 25 measures · 18 dimensions · 6 flags · 2 time · 1 excluded") and `RoleTable` sections in order KPI roles, Measures, Dimensions, Flags, Time, Excluded — each section header has a one-line explanation (e.g. Measures: "Numeric columns used in analysis, trends and predictions"; Excluded: "Identifiers and free text — not analysed"). Badge "Used in analysis" on measure/dimension/flag/time rows instead of "Low / unmapped".
  - `DatasetsPage` shows niches as small badges (primary first).

- [ ] **Step 1: Write failing tests:** NicheCards selects up to 3, blocks 4th with hint, primary badge moves on deselect; RoleTable groups rows into sections by `usage`, shows "Used in analysis" for a measure row, dropdown for a numeric column does not offer `city`.
- [ ] **Step 2:** Run `docker compose run --rm frontend npx vitest run` → FAIL.
- [ ] **Step 3:** Implement; update the E2E to pick two niches (Delivery Logistics + Finance) and assert the "KPI roles" section contains role `delivery_time` with "High".
- [ ] **Step 4:** Run vitest, `npx tsc --noEmit`, and E2E (`cd e2e && PW_CHANNEL=chrome npx playwright test`, stack rebuilt) → PASS.
- [ ] **Step 5:** Commit `feat: multi-niche picker and usage-grouped roles review`.
