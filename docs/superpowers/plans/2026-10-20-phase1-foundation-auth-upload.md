# Phase 1 — Foundation, Auth, Upload & App Shell Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Dockerised app where a user can register, log in securely, upload a CSV/Excel dataset with a niche, see it profiled (types, semantic roles with confidence, capabilities), correct roles, manage/delete datasets — inside the themed app shell with a collapsible sidebar.

**Architecture:** FastAPI (sync SQLAlchemy 2.0 + Alembic) over PostgreSQL; feature modules under `backend/app/<feature>/` each with `models.py`, `service.py`, `router.py`. React SPA (Vite) talks to `/api` through the Vite dev proxy so auth cookies are same-origin. Files are Fernet-encrypted under `DATA_DIR/<user_id>/`.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2.0, Alembic, psycopg 3, argon2-cffi, PyJWT, slowapi, cryptography, pandas, openpyxl, xlrd, charset-normalizer, PyYAML, pytest + httpx; React 18, TypeScript, Vite 5, Tailwind CSS 3.4, React Router 6, TanStack Query 5, lucide-react, Vitest + React Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-10-20-ai-analytics-platform-design.md` (§2–§5, §6.1, §8.1, §8.3–§8.5, §9, §10). Also obey `CLAUDE.md`.

## Global Constraints

- Uploads: extensions `.csv`, `.xlsx`, `.xls` only; max 50 MB (`MAX_UPLOAD_MB=50`); magic-byte check; generated filenames under `DATA_DIR/<user_id>/`.
- Passwords: argon2id; policy ≥ 10 chars and not all one character class (lower/upper/digit/symbol).
- Access JWT: 15 min, HS256, secret `JWT_SECRET`; held in memory client-side only (never localStorage).
- Refresh token: 7 days, httpOnly, Secure, SameSite=Strict cookie named `refresh_token`, path `/api/auth`; stored server-side only as SHA-256 hash; rotated on every refresh; reuse of a revoked token revokes its whole `family_id`.
- Lockout: 5 failed logins → `locked_until = now + 15 min`.
- Rate limits: login 5/min/IP, register 3/min/IP.
- Every data query filters by `owner_id = current_user.id`; non-owned IDs return **404**.
- Error body always `{"code": str, "message": str, "details": object|null}`.
- Audit actions: `register, login, login_failed, logout, upload, delete, delete_all, delete_account`.
- Never log passwords, tokens, or dataset contents.
- Theme tokens only (`primary #5C7E8F`, `muted #A2A2A2`, `frost #D4DDE2`, `white #FFFFFF`) — no raw hex in components. Inter font, rounded-xl cards, blur only on sidebar and top bar.
- Niche ids: `sales_retail, delivery_logistics, hr_employee, finance, marketing, healthcare_ops, other`.
- Role confidence threshold 0.6; type inference parse-success threshold 0.95.
- Secrets only in `.env` (git-ignored); `.env.example` committed.

## Review Focus

1. **Non-UTF-8 or semicolon-delimited CSVs** (common from European Excel exports) — must parse correctly, not produce a one-column frame. → Task 7 test `test_reads_latin1_semicolon_csv`.
2. **Messy headers** (blank, duplicate, whitespace-padded column names) — must become unique, non-empty names. → Task 7 test `test_dedupes_and_fills_headers`.
3. **Empty or header-only file / Excel with empty first sheet** — clear `empty_dataset` 400, not a 500. → Task 7 test `test_header_only_csv_rejected`.
4. **Two tabs refreshing at once** — a single in-flight refresh client-side so token rotation doesn't trip reuse detection and log the user out. → Task 10 test `refresh is single-flight`.
5. **Email case/whitespace variants** (`" Ali@X.com"` vs `"ali@x.com"`) — same account for register-duplicate check and login. → Task 4 test `test_login_email_case_insensitive`.

---

## File Structure

```
docker-compose.yml, .env.example, README.md
docker/postgres-init.sql                      creates fyp_test database
backend/
  Dockerfile, pyproject.toml, alembic.ini, alembic/ (env.py, versions/)
  app/main.py                                 create_app(): routers, middleware, error handlers
  app/core/config.py  db.py  errors.py  middleware.py  ratelimit.py
  app/audit/models.py  service.py
  app/auth/models.py  passwords.py  tokens.py  service.py  deps.py  schemas.py  router.py
  app/datasets/models.py  validation.py  storage.py  reader.py  service.py  schemas.py  router.py
  app/niches/roles.py  registry.py  templates/<niche_id>.yaml
  app/pipeline/profile.py  roles.py  capabilities.py
  tests/conftest.py  tests/fixtures/*  tests/<module>/test_*.py
frontend/
  Dockerfile, package.json, vite.config.ts, tailwind.config.ts, index.html
  src/main.tsx  App.tsx  index.css
  src/lib/api.ts  tokenStore.ts
  src/auth/AuthProvider.tsx  ProtectedRoute.tsx
  src/components/ui/  (Button, Card, Badge, Input, Skeleton, EmptyState, Toast)
  src/components/layout/AppShell.tsx  Sidebar.tsx  TopBar.tsx
  src/components/PasswordStrength.tsx  NicheCards.tsx  FileDropzone.tsx  DataPreviewTable.tsx  RoleTable.tsx
  src/pages/LoginPage.tsx  RegisterPage.tsx  NewAnalysisPage.tsx  RolesReviewPage.tsx  DatasetsPage.tsx  DashboardPage.tsx  SettingsPage.tsx
e2e/  playwright.config.ts  tests/phase1.spec.ts
samples/  one CSV per niche
```

---

### Task 1: Scaffold, Docker Compose, config, DB, error shape, health check

**Files:**
- Create: `docker-compose.yml`, `.env.example`, `docker/postgres-init.sql`, `backend/Dockerfile`, `backend/pyproject.toml`, `backend/alembic.ini`, `backend/alembic/env.py`, `backend/app/main.py`, `backend/app/core/{config,db,errors,middleware}.py`
- Test: `backend/tests/conftest.py`, `backend/tests/core/test_app.py`

**Interfaces:**
- Produces:
  - `Settings` (pydantic-settings, reads env): `DATABASE_URL`, `TEST_DATABASE_URL`, `JWT_SECRET`, `FILE_ENCRYPTION_KEY`, `FRONTEND_ORIGIN="http://localhost:5173"`, `DATA_DIR="/data"`, `MAX_UPLOAD_MB=50`, `ACCESS_TOKEN_MINUTES=15`, `REFRESH_TOKEN_DAYS=7`, `COOKIE_SECURE=True`; `get_settings() -> Settings` (lru_cached).
  - `app.core.db`: `Base` (DeclarativeBase), `engine`, `SessionLocal`, `get_db() -> Iterator[Session]`.
  - `app.core.errors`: `class AppError(Exception)(code: str, message: str, status_code: int = 400, details: dict | None = None)`; `register_error_handlers(app)` mapping `AppError`, `RequestValidationError` (→ 422 `validation_error`), `HTTPException`, and unhandled `Exception` (→ 500 `internal_error`, no stack in body) to the uniform body.
  - `app.core.middleware.SecurityHeadersMiddleware` adding `Content-Security-Policy: default-src 'self'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
  - `create_app() -> FastAPI` in `app/main.py`; CORS allows only `FRONTEND_ORIGIN` with credentials; `GET /api/health -> {"status": "ok"}`.
  - Test fixtures in `conftest.py`: `db` (Session bound to `TEST_DATABASE_URL`, schema created via `Base.metadata.create_all` once per session, each test wrapped in a rolled-back transaction), `client` (TestClient with `get_db` overridden), `tmp_data_dir` (overrides `DATA_DIR`, yields a `Path`), `client_with_raising_route`, `disable_rate_limit`, `fixture_bytes(name) -> bytes` (reads `tests/fixtures/`), and helper `assert_app_error(fn, code)`. Dev deps: `pytest`, `httpx`, `pytest-freezer`.

- [ ] **Step 1:** Write `docker-compose.yml` with services `db` (postgres:16, volume `pgdata`, mounts `docker/postgres-init.sql` to create `fyp_test`, healthcheck `pg_isready`), `backend` (build `./backend`, port 8000, env_file `.env`, volume `filedata:/data`, `depends_on: db: condition: service_healthy`, command `sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --reload"`, source bind-mounted), `frontend` (build `./frontend`, port 5173, `npm run dev -- --host`, source bind-mounted, anonymous volume for `node_modules`). Write `.env.example` with every `Settings` field (placeholder secrets and a comment showing how to generate a Fernet key).
- [ ] **Step 2: Write failing tests** in `tests/core/test_app.py`:

```python
def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}

def test_security_headers(client):
    h = client.get("/api/health").headers
    assert h["x-frame-options"] == "DENY"
    assert h["x-content-type-options"] == "nosniff"

def test_unknown_route_uses_error_shape(client):
    body = client.get("/api/nope").json()
    assert set(body) == {"code", "message", "details"}

def test_app_error_shape(client_with_raising_route):  # fixture adds a route raising AppError("boom", "Boom", 418)
    r = client_with_raising_route.get("/raise")
    assert r.status_code == 418 and r.json()["code"] == "boom"
```

- [ ] **Step 3:** Run `docker compose run --rm backend pytest tests/core -v` → FAIL (module not found).
- [ ] **Step 4:** Implement config, db, errors, middleware, `create_app()`, Alembic env reading `get_settings().DATABASE_URL` and `Base.metadata`.
- [ ] **Step 5:** Run `docker compose run --rm backend pytest tests/core -v` → 4 passed. Run `docker compose up -d db backend` and `curl http://localhost:8000/api/health` → `{"status":"ok"}`.
- [ ] **Step 6:** Commit `chore: scaffold backend, docker compose, error handling`.

---

### Task 2: User, refresh token, and audit log models + migration

**Files:**
- Create: `backend/app/auth/models.py`, `backend/app/audit/models.py`, `backend/app/audit/service.py`, `backend/alembic/versions/0001_auth_audit.py`
- Test: `backend/tests/audit/test_audit.py`

**Interfaces:**
- Produces:
  - `User`: `id UUID pk default uuid4`, `email str unique` (stored lowercased+stripped), `password_hash str`, `full_name str`, `created_at`, `last_login_at nullable`, `failed_login_count int default 0`, `locked_until nullable` (all timestamps timezone-aware UTC).
  - `RefreshToken`: `id UUID`, `user_id FK users ON DELETE CASCADE`, `token_hash str unique`, `family_id UUID index`, `expires_at`, `revoked_at nullable`, `user_agent str nullable`, `ip str nullable`, `created_at`.
  - `AuditLog`: `id bigint`, `user_id FK users ON DELETE SET NULL nullable`, `action str`, `ip str nullable`, `metadata_ JSONB` (column name `metadata`), `created_at`.
  - `record_audit(db: Session, action: str, user_id: UUID | None, ip: str | None, metadata: dict | None = None) -> None` (adds, does not commit).

- [ ] **Step 1: Write failing test:** `test_record_audit_persists` — call `record_audit(db, "login", user.id, "1.2.3.4", {"ua": "x"})`, flush, query → one row with matching action/ip/metadata. `test_audit_survives_user_delete` — delete user, row remains with `user_id is None`.
- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/audit -v` → FAIL.
- [ ] **Step 3:** Implement models and `record_audit`; generate migration with `alembic revision --autogenerate -m auth_audit`, rename to `0001_auth_audit.py`, review it.
- [ ] **Step 4:** Run tests → PASS; run `docker compose run --rm backend alembic upgrade head` → no errors.
- [ ] **Step 5:** Commit `feat: add user, refresh token, audit log models`.

---

### Task 3: Password hashing/policy and token utilities

**Files:**
- Create: `backend/app/auth/passwords.py`, `backend/app/auth/tokens.py`
- Test: `backend/tests/auth/test_passwords.py`, `backend/tests/auth/test_tokens.py`

**Interfaces:**
- Produces:
  - `hash_password(password: str) -> str` (argon2id via `argon2.PasswordHasher`)
  - `verify_password(password_hash: str, password: str) -> bool` (False on mismatch, never raises)
  - `validate_password_policy(password: str) -> None` raises `AppError("weak_password", ..., 400)`
  - `create_access_token(user_id: UUID) -> str` (claims `sub`, `exp`, `iat`, `type="access"`)
  - `decode_access_token(token: str) -> UUID` raises `AppError("invalid_token", ..., 401)` on bad/expired/wrong type
  - `new_refresh_token() -> tuple[str, str]` (raw = `secrets.token_urlsafe(48)`, hash)
  - `hash_token(raw: str) -> str` (SHA-256 hex)

- [ ] **Step 1: Write failing tests:**

```python
def test_hash_is_argon2id_and_verifies():
    h = hash_password("CorrectHorse9!")
    assert h.startswith("$argon2id$") and verify_password(h, "CorrectHorse9!")
    assert verify_password(h, "wrong") is False

@pytest.mark.parametrize("pw", ["short1A!", "aaaaaaaaaaaa", "1234567890"])
def test_weak_passwords_rejected(pw):
    with pytest.raises(AppError) as e: validate_password_policy(pw)
    assert e.value.code == "weak_password"

def test_policy_accepts_mixed():
    validate_password_policy("longpassword1")  # 13 chars, two classes

def test_access_token_roundtrip_and_expiry(freezer):  # pytest-freezer
    uid = uuid4(); t = create_access_token(uid)
    assert decode_access_token(t) == uid
    freezer.tick(timedelta(minutes=16))
    with pytest.raises(AppError): decode_access_token(t)

def test_refresh_token_hash_matches():
    raw, h = new_refresh_token()
    assert hash_token(raw) == h and raw != h
```

- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/auth/test_passwords.py tests/auth/test_tokens.py -v` → FAIL.
- [ ] **Step 3:** Implement both modules.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: add password hashing, policy, and token utilities`.

---

### Task 4: Auth service and endpoints (register, login, refresh, logout, me, delete account)

**Files:**
- Create: `backend/app/auth/{schemas,service,deps,router}.py`, `backend/app/core/ratelimit.py`
- Modify: `backend/app/main.py` (include router, attach limiter)
- Test: `backend/tests/auth/test_auth_api.py`

**Interfaces:**
- Consumes: Task 2 models, Task 3 utilities, `record_audit`.
- Produces:
  - Schemas: `RegisterIn(email: EmailStr, password: str, full_name: str 1–100 chars)`, `LoginIn(email, password)`, `UserOut(id, email, full_name, created_at)`, `TokenOut(access_token: str, token_type="bearer", user: UserOut)`.
  - `get_current_user(db, authorization header) -> User` in `deps.py` (401 `invalid_token` if missing/invalid/user gone).
  - `app.core.ratelimit.limiter` (slowapi `Limiter`, key = client IP); 429 rendered in the uniform error shape with code `rate_limited`.
  - Endpoints (prefix `/api/auth`):
    - `POST /register` (3/min) → 201 `TokenOut` + sets refresh cookie; 409 `email_taken`; 400 `weak_password`.
    - `POST /login` (5/min) → 200 `TokenOut` + cookie; 401 `invalid_credentials` (same message for unknown email and wrong password); 423 `account_locked` with `details.locked_until`.
    - `POST /refresh` → 200 `TokenOut` + new cookie (old token revoked); 401 `invalid_refresh`; reuse of revoked token → revoke family, 401 `refresh_reuse`.
    - `POST /logout` → 204, revokes current refresh token, clears cookie.
    - `GET /me` → `UserOut`.
    - `DELETE /me` (body `{password}`) → 204; verifies password; deletes user files dir and user (cascade); audits `delete_account` before delete.

- [ ] **Step 1: Write failing tests** (helper `register(client, email="a@x.com", pw="longpassword1")`):

```python
def test_register_sets_httponly_cookie(client):
    r = register(client)
    assert r.status_code == 201 and r.json()["access_token"]
    c = r.headers["set-cookie"].lower()
    assert "refresh_token=" in c and "httponly" in c and "samesite=strict" in c and "path=/api/auth" in c

def test_register_duplicate_email_case_insensitive(client):
    register(client, email="Ali@X.com")
    assert register(client, email=" ali@x.com ").json()["code"] == "email_taken"

def test_login_email_case_insensitive(client):
    register(client, email="ali@x.com")
    assert client.post("/api/auth/login", json={"email": "ALI@x.com", "password": "longpassword1"}).status_code == 200

def test_wrong_password_and_unknown_email_identical(client):
    register(client)
    a = client.post("/api/auth/login", json={"email": "a@x.com", "password": "bad"}).json()
    b = client.post("/api/auth/login", json={"email": "no@x.com", "password": "bad"}).json()
    assert a == b and a["code"] == "invalid_credentials"

def test_lockout_after_five_failures(client, disable_rate_limit):
    register(client)
    for _ in range(5): client.post("/api/auth/login", json={"email": "a@x.com", "password": "bad"})
    r = client.post("/api/auth/login", json={"email": "a@x.com", "password": "longpassword1"})
    assert r.status_code == 423 and r.json()["code"] == "account_locked"

def test_refresh_rotates_and_reuse_revokes_family(client):
    register(client); old = client.cookies["refresh_token"]
    assert client.post("/api/auth/refresh").status_code == 200
    newer = client.cookies["refresh_token"]
    client.cookies.set("refresh_token", old, path="/api/auth")
    assert client.post("/api/auth/refresh").json()["code"] == "refresh_reuse"
    client.cookies.set("refresh_token", newer, path="/api/auth")   # same family → revoked too
    assert client.post("/api/auth/refresh").status_code == 401

def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401

def test_logout_revokes(client):
    tok = register(client).json()["access_token"]
    assert client.post("/api/auth/logout").status_code == 204
    assert client.post("/api/auth/refresh").status_code == 401

def test_login_rate_limited(client):
    for _ in range(6): r = client.post("/api/auth/login", json={"email": "a@x.com", "password": "x"})
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"

def test_audit_events_written(client, db):
    register(client); client.post("/api/auth/login", json={"email": "a@x.com", "password": "bad"})
    actions = [a.action for a in db.query(AuditLog).order_by(AuditLog.id)]
    assert actions == ["register", "login_failed"]

def test_delete_account_requires_password_and_cascades(client, db): ...
    # wrong password → 401 invalid_credentials; correct → 204, User row gone, RefreshToken rows gone
```

- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/auth/test_auth_api.py -v` → FAIL.
- [ ] **Step 3:** Implement. Notes: normalise email with `.strip().lower()` in the schema validator; reset `failed_login_count` on success; a lock that has expired resets the counter; client IP from `request.client.host`; `disable_rate_limit` fixture sets `limiter.enabled = False`.
- [ ] **Step 4:** Run → all PASS.
- [ ] **Step 5:** Commit `feat: add auth endpoints with rotation, lockout, rate limiting, audit`.

---

### Task 5: Niche registry, role vocabulary, and synonym templates

**Files:**
- Create: `backend/app/niches/roles.py`, `backend/app/niches/registry.py`, `backend/app/niches/templates/{sales_retail,delivery_logistics,hr_employee,finance,marketing,healthcare_ops,other}.yaml`
- Test: `backend/tests/niches/test_registry.py`

**Interfaces:**
- Produces:
  - `ROLES: dict[str, RoleSpec]` where `RoleSpec(expected_type: Literal["numeric","datetime","categorical","id","text","boolean"], non_negative: bool = False)`. Roles: `date, revenue, cost, profit, price, quantity, discount, salary, age, tenure, rating, delivery_time, promised_time, distance, order_id, customer_id, employee_id, product, category, region, department, status, channel, campaign, gender, patient_id, diagnosis, length_of_stay`.
  - `NICHE_IDS: tuple[str, ...]` (Global Constraints order) and `NICHE_LABELS: dict[str, str]`.
  - `load_synonyms(niche: str) -> dict[str, list[str]]` (role → lowercase name patterns); merges the niche YAML with `other.yaml` (common roles like `date`, `revenue`); raises `AppError("unknown_niche", 400)`.
  - YAML shape (KPIs are added in Phase 3 under a `kpis:` key):

```yaml
label: Delivery Logistics
synonyms:
  delivery_time: [delivery_time, delivery_hours, transit_time, actual_delivery, delivery_duration]
  promised_time: [promised_time, sla_hours, eta, expected_delivery]
  status: [status, delivery_status, order_status]
```

- [ ] **Step 1: Write failing tests:** every `NICHE_IDS` entry loads; every role key in every YAML exists in `ROLES`; `load_synonyms("delivery_logistics")` contains `delivery_time` and also `date` (from `other`); `load_synonyms("nope")` raises `unknown_niche`.
- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/niches -v` → FAIL.
- [ ] **Step 3:** Implement and write the seven YAMLs (each niche: the roles relevant to it, 3–6 synonyms each).
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: add niche registry and role synonym templates`.

---

### Task 6: Profiler — type inference, role detection, capabilities

**Files:**
- Create: `backend/app/pipeline/profile.py`, `backend/app/pipeline/roles.py`, `backend/app/pipeline/capabilities.py`
- Test: `backend/tests/pipeline/test_profile.py`, `test_roles.py`, `test_capabilities.py`

**Interfaces:**
- Consumes: `ROLES`, `load_synonyms`.
- Produces:
  - `infer_column_type(s: pd.Series) -> str` — one of `numeric, datetime, categorical, boolean, text, id`. Rules in order: all-null → `text`; boolean if values ⊆ {true,false,yes,no,0,1,y,n} (case-insensitive); numeric if ≥ 95% of non-null parse with `pd.to_numeric` after stripping currency symbols `$€£₹`, thousands commas and `%`; datetime if ≥ 95% parse with `pd.to_datetime(errors="coerce")` and the column is not numeric; id if unique ratio ≥ 0.95 and name matches `id|code|number|no$` or is non-numeric string with unique ratio = 1; categorical if unique count ≤ max(20, 5% of rows); else `text`.
  - `detect_roles(df: pd.DataFrame, types: dict[str, str], synonyms: dict[str, list[str]]) -> dict[str, dict]` → `{column: {"role": str | None, "confidence": float}}`. Scoring (column name normalised to snake_case):

```
name score: exact synonym match 0.9; synonym contained in name (or name in synonym) 0.7; else 0
if name score == 0 or type incompatible with ROLES[role].expected_type: candidate rejected
plausibility: if non_negative and any value < 0 → −0.3, else +0.1   (cap at 1.0)
each role goes to its single highest-confidence column; ties → leftmost column
confidence < 0.6 → role None (confidence still reported)
```

  - `compute_capabilities(columns: dict[str, dict], row_count: int) -> dict[str, bool]` where each `columns[c]` has `type`, `role`, `unique_count`: `has_datetime` (any datetime column), `has_numeric_target` (any numeric non-id column), `has_categorical_target` (categorical with 2–20 unique), `has_segments` (categorical with 2–50 unique), `min_rows_for_ml` (`row_count >= 100`).
  - `profile_dataframe(df: pd.DataFrame, niche: str) -> dict` → `{"row_count", "col_count", "columns": {name: {"type", "role", "confidence", "missing_pct", "unique_count", "sample_values": list[str] (≤ 5)}}, "capabilities": {...}}`.

- [ ] **Step 1: Write failing tests:**

```python
@pytest.mark.parametrize("values,expected", [
    (["$1,200", "300", "45.5%", None], "numeric"),
    (["2024-01-03", "2024-02-11", "2024-03-09"], "datetime"),
    (["yes", "No", "YES"], "boolean"),
    (["A", "B", "A", "C"] * 10, "categorical"),
])
def test_infer_types(values, expected): assert infer_column_type(pd.Series(values)) == expected

def test_id_column_detected():
    s = pd.Series([f"ORD-{i}" for i in range(200)], name="order_id")
    assert infer_column_type(s) == "id"

def test_detects_logistics_roles():
    df = pd.DataFrame({"Delivery Hours": [5, 7], "SLA Hours": [6, 6], "Status": ["delivered", "late"]})
    types = {c: infer_column_type(df[c]) for c in df}
    roles = detect_roles(df, types, load_synonyms("delivery_logistics"))
    assert roles["Delivery Hours"]["role"] == "delivery_time" and roles["SLA Hours"]["role"] == "promised_time"

def test_negative_values_reduce_confidence_below_threshold():
    df = pd.DataFrame({"revenue_total": [-5, 10, 20]})   # contained match 0.7 − 0.3 = 0.4
    r = detect_roles(df, {"revenue_total": "numeric"}, load_synonyms("sales_retail"))
    assert r["revenue_total"]["role"] is None and r["revenue_total"]["confidence"] == pytest.approx(0.4)

def test_type_incompatible_rejected():
    df = pd.DataFrame({"date": ["x", "y"]})
    assert detect_roles(df, {"date": "text"}, load_synonyms("other"))["date"]["role"] is None

def test_capabilities_small_dataset():
    caps = compute_capabilities({"d": {"type": "datetime", "role": "date", "unique_count": 10}}, row_count=50)
    assert caps["has_datetime"] and not caps["min_rows_for_ml"]
```

- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/pipeline -v` → FAIL.
- [ ] **Step 3:** Implement the three modules.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: add dataset profiler with type, role, and capability detection`.

---

### Task 7: Upload validation, robust reader, encrypted storage

**Files:**
- Create: `backend/app/datasets/validation.py`, `backend/app/datasets/reader.py`, `backend/app/datasets/storage.py`
- Test: `backend/tests/datasets/test_validation.py`, `test_reader.py`, `test_storage.py`; fixtures in `backend/tests/fixtures/` (`latin1_semicolon.csv`, `messy_headers.csv`, `header_only.csv`, `tiny.xlsx`, `fake.xlsx` = text renamed)

**Interfaces:**
- Produces:
  - `sanitize_filename(name: str) -> str` (basename only, strips path separators/control chars, max 255).
  - `validate_upload(filename: str, head: bytes, size: int) -> Literal["csv","xlsx","xls"]`; errors (`AppError`): `unsupported_type` 415, `file_too_large` 413, `content_mismatch` 415. Magic bytes: xlsx `PK\x03\x04`; xls `D0 CF 11 E0 A1 B1 1A E1`; csv = decodes as text (no NUL bytes in first 8 KB).
  - `read_dataframe(raw: bytes, kind: str) -> pd.DataFrame` — CSV: detect encoding with `charset_normalizer`, sniff delimiter among `, ; \t |` via `csv.Sniffer` on first 64 KB; Excel: first sheet with data (`openpyxl` / `xlrd`). Headers: strip; blank → `column_<n>`; duplicates → `name_2`, `name_3`. Raises `AppError("empty_dataset", 400)` if 0 data rows or 0 columns, `AppError("parse_error", 400)` if unreadable.
  - `store_encrypted(user_id: UUID, raw: bytes) -> str` (writes `DATA_DIR/<user_id>/<uuid4>.bin`, returns path relative to `DATA_DIR`); `load_decrypted(rel_path: str) -> bytes`; `delete_stored(rel_path: str) -> None` (missing file ok); `delete_user_dir(user_id: UUID) -> None`. Fernet key from `FILE_ENCRYPTION_KEY`.

- [ ] **Step 1: Write failing tests:**

```python
def test_rejects_exe_extension(): assert_app_error(lambda: validate_upload("a.exe", b"MZ", 10), "unsupported_type")
def test_rejects_oversize(): assert_app_error(lambda: validate_upload("a.csv", b"a,b", 51 * 1024 * 1024), "file_too_large")
def test_rejects_renamed_text_as_xlsx(): assert_app_error(lambda: validate_upload("a.xlsx", b"hello", 5), "content_mismatch")
def test_sanitize_strips_paths(): assert sanitize_filename("../../etc/pass\x00wd.csv") == "passwd.csv"

def test_reads_latin1_semicolon_csv(fixture_bytes):
    df = read_dataframe(fixture_bytes("latin1_semicolon.csv"), "csv")
    assert list(df.columns) == ["Café", "Montant", "Région"] and len(df) == 3

def test_dedupes_and_fills_headers(fixture_bytes):   # header row: " id ,,id,amount"
    assert list(read_dataframe(fixture_bytes("messy_headers.csv"), "csv").columns) == ["id", "column_2", "id_2", "amount"]

def test_header_only_csv_rejected(fixture_bytes):
    assert_app_error(lambda: read_dataframe(fixture_bytes("header_only.csv"), "csv"), "empty_dataset")

def test_reads_xlsx(fixture_bytes): assert len(read_dataframe(fixture_bytes("tiny.xlsx"), "xlsx")) > 0

def test_storage_encrypts_at_rest(tmp_data_dir):
    p = store_encrypted(uuid4(), b"secret,data")
    assert b"secret" not in (tmp_data_dir / p).read_bytes() and load_decrypted(p) == b"secret,data"
```

- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/datasets -v` → FAIL.
- [ ] **Step 3:** Implement the three modules and create fixtures.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: add upload validation, robust CSV/Excel reader, encrypted storage`.

---

### Task 8: Dataset model and endpoints (upload, list, get, preview, roles, delete)

**Files:**
- Create: `backend/app/datasets/{models,schemas,service,router}.py`, `backend/alembic/versions/0002_datasets.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/datasets/test_datasets_api.py`

**Interfaces:**
- Consumes: Tasks 4, 6, 7.
- Produces:
  - `Dataset` (spec §4 columns; `cleaned_path` nullable, used in Phase 2) and `DatasetProfile(dataset_id PK/FK CASCADE, columns JSONB, role_overrides JSONB default {}, capabilities JSONB)`.
  - `effective_columns(profile: DatasetProfile) -> dict` — profile columns with `role_overrides` applied (override sets `role` and `confidence=1.0`, `source="user"`); later phases read roles only through this.
  - Endpoints (prefix `/api/datasets`, all require auth, all owner-scoped):
    - `POST ""` multipart `file`, form `niche` → 201 `DatasetOut{id, original_name, niche, row_count, col_count, size_bytes, created_at, profile: {columns, capabilities}}`. Reads upload in 1 MB chunks and aborts with 413 once size exceeds limit (never buffers more than limit + 1 chunk). Duplicate content (same `file_hash` for same owner) is allowed. Audits `upload` (metadata: dataset id, size — never contents).
    - `GET ""` → list (newest first) of `DatasetOut` without profile.
    - `GET "/{id}"` → `DatasetOut`.
    - `GET "/{id}/preview"` → `{columns: [str], rows: [[str|null]]}` first 20 rows, values stringified.
    - `PATCH "/{id}/roles"` body `{overrides: {column: role | null}}` → updated `DatasetOut`; 400 `unknown_column` / `unknown_role`; recomputes capabilities.
    - `DELETE "/{id}"` → 204, deletes file + rows, audits `delete`.
    - `DELETE ""` → 204, deletes all the user's datasets, audits `delete_all`.

- [ ] **Step 1: Write failing tests** (helpers `auth_headers(client, email)`, `upload(client, headers, path, niche)`):

```python
def test_upload_profiles_dataset(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    r = upload(client, h, "samples/delivery_logistics.csv", "delivery_logistics")
    assert r.status_code == 201
    cols = r.json()["profile"]["columns"]
    assert any(c["role"] == "delivery_time" for c in cols.values())

def test_other_user_gets_404_everywhere(client, tmp_data_dir):
    ds = upload(client, auth_headers(client, "a@x.com"), "samples/sales_retail.csv", "sales_retail").json()["id"]
    hb = auth_headers(client, "b@x.com")
    for method, url in [("get", f"/api/datasets/{ds}"), ("get", f"/api/datasets/{ds}/preview"),
                        ("patch", f"/api/datasets/{ds}/roles"), ("delete", f"/api/datasets/{ds}")]:
        assert client.request(method.upper(), url, headers=hb, json={"overrides": {}}).status_code == 404
    assert client.get("/api/datasets", headers=hb).json() == []

def test_preview_limited_to_20_rows(...): assert len(preview["rows"]) == 20
def test_role_override_applies_and_recomputes(...): # set a column's role → returned role matches, confidence 1.0
def test_unknown_role_rejected(...): assert r.json()["code"] == "unknown_role"
def test_oversize_streamed_upload_rejected(client, monkeypatch): # MAX_UPLOAD_MB=1, send 2 MB → 413 file_too_large
def test_unknown_niche_rejected(...): assert r.json()["code"] == "unknown_niche"
def test_delete_removes_file(client, tmp_data_dir): # after DELETE, stored file no longer exists, GET → 404
def test_delete_all(client, tmp_data_dir): # two uploads, DELETE /api/datasets → list empty
```

- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/datasets/test_datasets_api.py -v` → FAIL.
- [ ] **Step 3:** Implement model, migration (`alembic revision --autogenerate -m datasets` → `0002_datasets.py`), service, router. Also make `DELETE /api/auth/me` call `delete_user_dir`.
- [ ] **Step 4:** Run full backend suite `docker compose run --rm backend pytest -v` → all PASS.
- [ ] **Step 5:** Commit `feat: add dataset upload, profiling, role overrides, and deletion endpoints`.

---

### Task 9: Sample datasets (one per niche)

**Files:**
- Create: `samples/generate_samples.py`, `samples/{sales_retail,delivery_logistics,hr_employee,finance,marketing,healthcare_ops}.csv`
- Test: `backend/tests/samples/test_samples.py`

**Interfaces:**
- Produces: deterministic (seed 42) CSVs of 500–2,000 rows each with a date column, realistic role-named columns, ~3% missing cells, a few duplicate rows, and a few outliers (needed by Phase 2 cleaning). Mount `./samples` read-only into the backend container at `/samples`.

- [ ] **Step 1: Write failing test:** for each niche CSV, `profile_dataframe(read_dataframe(bytes, "csv"), niche)` maps at least 3 roles with confidence ≥ 0.6 and `capabilities["has_datetime"]` and `min_rows_for_ml` are True.
- [ ] **Step 2:** Run `docker compose run --rm backend pytest tests/samples -v` → FAIL.
- [ ] **Step 3:** Write `generate_samples.py` (numpy + pandas) and run it with `python samples/generate_samples.py`.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: add generated sample datasets per niche`.

---

### Task 10: Frontend scaffold, theme tokens, API client, auth state

**Files:**
- Create: `frontend/{Dockerfile,package.json,vite.config.ts,tailwind.config.ts,postcss.config.js,index.html,tsconfig.json}`, `frontend/src/{main.tsx,App.tsx,index.css}`, `frontend/src/lib/{tokenStore,api}.ts`, `frontend/src/auth/{AuthProvider,ProtectedRoute}.tsx`, `frontend/src/components/ui/{Button,Card,Badge,Input,Skeleton,EmptyState,Toast}.tsx`
- Test: `frontend/src/lib/api.test.ts`

**Interfaces:**
- Produces:
  - Tailwind `theme.extend.colors`: `primary` scale 50–900 generated from `#5C7E8F` (500 = `#5C7E8F`), `muted` (`DEFAULT #A2A2A2` + 100–700 scale), `frost` (`DEFAULT #D4DDE2`, `light`, `dark`), `white`; `success`, `warning`, `danger` desaturated (e.g. `#5E8C6A`, `#B8925A`, `#A65E5E`); `fontFamily.sans: ["Inter", ...]`; Inter loaded from Google Fonts in `index.html`.
  - Vite proxy: `/api → http://backend:8000` (env `VITE_API_TARGET`, default `http://localhost:8000`).
  - `tokenStore`: `getAccessToken(): string | null`, `setAccessToken(t: string | null): void` (module variable only).
  - `api.ts`: `class ApiError extends Error { code: string; status: number; details: unknown }`; `apiFetch<T>(path: string, init?: RequestInit): Promise<T>` — adds `Authorization: Bearer`, `credentials: "include"`; on 401 (except for `/api/auth/*`) calls `refreshAccessToken()` once then retries once; non-2xx throws `ApiError` from the uniform body. `refreshAccessToken(): Promise<boolean>` — **single-flight**: concurrent callers share one in-flight promise.
  - `AuthProvider` / `useAuth(): { user: User | null; status: "loading" | "authenticated" | "anonymous"; login(email, password); register(fullName, email, password); logout() }` — on mount calls refresh to restore session.
  - `ProtectedRoute` — redirects anonymous users to `/login`, shows full-page skeleton while loading.
  - UI primitives use only theme tokens: `Button` variants `primary | secondary | ghost | danger`, `Card` (white, `rounded-xl`, `border-frost`), `Badge` tones `neutral | primary | success | warning | danger`, `Skeleton`, `EmptyState({icon, title, description, action})`, `Toast` provider + `useToast()`.

- [ ] **Step 1:** Scaffold Vite React-TS app in `frontend/`, add dependencies, Tailwind config, Vitest config (jsdom).
- [ ] **Step 2: Write failing tests** in `api.test.ts` (mock `fetch`):

```ts
it("refresh is single-flight", async () => {
  // two concurrent apiFetch calls both get 401 → exactly one POST /api/auth/refresh, both retried and resolve
  expect(refreshCalls).toBe(1);
});
it("throws ApiError with server code", async () => {
  // 409 {code:"email_taken"} → rejects with ApiError code "email_taken", status 409
});
it("does not refresh on auth endpoints", async () => {
  // 401 from /api/auth/login → no refresh call, rejects
});
```

- [ ] **Step 3:** Run `docker compose run --rm frontend npx vitest run src/lib` → FAIL.
- [ ] **Step 4:** Implement tokenStore, api, AuthProvider, ProtectedRoute, UI primitives.
- [ ] **Step 5:** Run → PASS.
- [ ] **Step 6:** Commit `feat: scaffold frontend with theme tokens, API client, auth state`.

---

### Task 11: Login and Register pages

**Files:**
- Create: `frontend/src/pages/LoginPage.tsx`, `RegisterPage.tsx`, `frontend/src/components/PasswordStrength.tsx`
- Modify: `frontend/src/App.tsx` (routes `/login`, `/register`)
- Test: `frontend/src/components/PasswordStrength.test.tsx`, `frontend/src/pages/LoginPage.test.tsx`

**Interfaces:**
- Consumes: `useAuth`, `ApiError`, UI primitives.
- Produces: `PasswordStrength({ password }: { password: string })` — `scorePassword(pw): 0|1|2|3|4` exported; 0 if < 10 chars or one class (mirrors backend policy), +1 per extra class, +1 if ≥ 14 chars, capped at 4; labels `Too weak | Weak | Fair | Good | Strong`; bar uses danger→warning→primary→success tokens.
- Layout: centred `Card` (max-w-md) on `bg-frost` page; product name + subtitle; Inter; error messages from `ApiError.code` mapped to friendly copy (`invalid_credentials` → "Email or password is incorrect.", `account_locked` → "Too many attempts. Try again after <time>.", `rate_limited` → "Too many attempts. Please wait a minute.", `email_taken` → "An account with this email already exists."). Register submit disabled while `scorePassword < 1`. After success navigate to `/new`.

- [ ] **Step 1: Write failing tests:** `scorePassword("short")===0`, `scorePassword("aaaaaaaaaaaa")===0`, `scorePassword("longpassword1")===1`, `scorePassword("Longpassword1!xyz")===4`; LoginPage renders "Email or password is incorrect." when `login` rejects with `ApiError("invalid_credentials")`.
- [ ] **Step 2:** Run `docker compose run --rm frontend npx vitest run` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: add login and register pages with password strength meter`.

---

### Task 12: App shell — collapsible sidebar and top bar

**Files:**
- Create: `frontend/src/components/layout/{AppShell,Sidebar,TopBar}.tsx`, `frontend/src/pages/DashboardPage.tsx`
- Modify: `frontend/src/App.tsx` (protected routes nested in `AppShell`)
- Test: `frontend/src/components/layout/Sidebar.test.tsx`

**Interfaces:**
- Produces:
  - `Sidebar({ collapsed, onToggle })` — width 256px expanded / 72px collapsed, `bg-frost/60 backdrop-blur border-r border-frost-dark`; nav items with lucide icons: New Analysis (`/new`, `PlusCircle`), Datasets (`/datasets`, `Database`), Dashboard (`/dashboard`, `LayoutDashboard`); section "Recent Runs" showing `EmptyState` "No analyses yet" (populated in Phase 2 — renders a `recentRuns` prop, default `[]`); bottom: Settings & Privacy (`/settings`, `ShieldCheck`), Logout (`LogOut`). Active item: `bg-primary-500 text-white`; collapsed mode shows icons with `title` tooltips and hides section labels.
  - Collapsed state persisted in `localStorage` key `sidebar:collapsed`, wrapped in try/catch.
  - `TopBar` — sticky, blurred, shows page title (from route) and user menu (name, email, logout).
  - `DashboardPage` — `EmptyState` "Run your first analysis" with button to `/new`.

- [ ] **Step 1: Write failing tests:** clicking the toggle collapses (labels hidden, icon `title`s present) and writes `localStorage["sidebar:collapsed"]==="true"`; active route item has `aria-current="page"`; Recent Runs empty state text visible when expanded.
- [ ] **Step 2:** Run `docker compose run --rm frontend npx vitest run` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: add collapsible sidebar app shell`.

---

### Task 13: New Analysis (upload + niche), Roles Review, Datasets, Settings pages

**Files:**
- Create: `frontend/src/components/{NicheCards,FileDropzone,DataPreviewTable,RoleTable}.tsx`, `frontend/src/pages/{NewAnalysisPage,RolesReviewPage,DatasetsPage,SettingsPage}.tsx`, `frontend/src/lib/datasets.ts`
- Test: `frontend/src/components/FileDropzone.test.tsx`, `RoleTable.test.tsx`

**Interfaces:**
- Consumes: Task 8 endpoints, `apiFetch`, UI primitives.
- Produces:
  - `datasets.ts`: `uploadDataset(file: File, niche: string, onProgress?: (pct: number) => void): Promise<Dataset>` (XHR for progress, with bearer token + same 401 refresh behaviour), `listDatasets()`, `getDataset(id)`, `getPreview(id)`, `updateRoles(id, overrides)`, `deleteDataset(id)`, `deleteAllDatasets()`, `deleteAccount(password)`; TS types mirror backend schemas.
  - `FileDropzone({ onFile })` — drag-and-drop + click; client-side pre-check of extension and 50 MB with inline error (server remains authoritative).
  - `NicheCards({ value, onChange })` — 7 cards (icon, label, one-line description) in a responsive grid; selected card `ring-2 ring-primary-500`.
  - `NewAnalysisPage` (`/new`): step 1 niche, step 2 file → upload with progress → navigate to `/datasets/:id/roles`.
  - `RolesReviewPage` (`/datasets/:id/roles`): `DataPreviewTable` (first 20 rows, sticky header, horizontal scroll inside card) + `RoleTable` (column, type, detected role dropdown, confidence `Badge`: ≥ 0.85 success "High", ≥ 0.6 warning "Medium", else neutral "Low / unmapped", sample values) + capability chips; "Save roles" calls `updateRoles`; primary "Continue" button disabled with tooltip "Analysis runs arrive in the next phase" (Phase 2 wires the checklist).
  - `DatasetsPage` (`/datasets`): table (name, niche, rows × cols, size, uploaded relative time) with open/delete actions, confirm dialog; skeleton while loading; empty state linking to `/new`.
  - `SettingsPage` (`/settings`): "Delete all my data" (confirm) and "Delete account" (password confirm) using danger buttons; privacy note describing encryption-at-rest and that the AI only sees aggregates.

- [ ] **Step 1: Write failing tests:** dropping `a.exe` shows "Only CSV and Excel files are supported"; 60 MB file shows "File exceeds 50 MB"; `RoleTable` renders badge "High" for 0.9, "Medium" for 0.7, "Low / unmapped" for 0.4 and calls `onChange(column, role)` when a dropdown changes.
- [ ] **Step 2:** Run `docker compose run --rm frontend npx vitest run` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run → PASS; manually: `docker compose up`, open `http://localhost:5173`, register, upload `samples/hr_employee.csv`, confirm roles appear, delete dataset.
- [ ] **Step 5:** Commit `feat: add upload, roles review, datasets, and settings pages`.

---

### Task 14: End-to-end test, README, CLAUDE.md commands

**Files:**
- Create: `e2e/package.json`, `e2e/playwright.config.ts`, `e2e/tests/phase1.spec.ts`, `README.md`
- Modify: `CLAUDE.md` (Status → "Phase 1 complete"; add Commands section)

**Interfaces:**
- Consumes: the running stack (`docker compose up -d`), `samples/`.

- [ ] **Step 1: Write the E2E test** (`baseURL http://localhost:5173`, unique email per run):

```ts
test("register → upload → roles review → delete", async ({ page }) => {
  // register via /register, land on /new
  // pick "Delivery Logistics", upload samples/delivery_logistics.csv
  // expect URL /datasets/<id>/roles, a row with role "delivery_time" and badge "High"
  // collapse sidebar → labels hidden; reload → still collapsed
  // /datasets → delete the dataset → empty state visible
  // logout → /login; visiting /datasets redirects to /login
});
```

- [ ] **Step 2:** Run `docker compose up -d` then `cd e2e && npx playwright install chromium && npx playwright test` → PASS (fix any defects found, in their owning task's files, with a regression test there).
- [ ] **Step 3:** Write `README.md`: prerequisites (Docker, Node 20 for E2E), setup (`cp .env.example .env`, generate keys with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and `python -c "import secrets; print(secrets.token_urlsafe(48))"`), `docker compose up`, URLs, test commands. Add the same commands to a `## Commands` section in `CLAUDE.md`.
- [ ] **Step 4:** Run the full suite once more: `docker compose run --rm backend pytest` and `docker compose run --rm frontend npx vitest run` → all PASS.
- [ ] **Step 5:** Commit `test: add phase 1 e2e test; docs: README and commands`.
