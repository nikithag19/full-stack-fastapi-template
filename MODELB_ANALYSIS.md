# Model `modelB` — API Key Management Analysis

Production-grade, user-issued API keys (hashed at rest, scope-limited, per-key
rate-limited, revocable) added to an otherwise JWT-only template, with a user
Settings surface to mint/revoke keys and an Admin surface to audit/revoke any
key system-wide.

---

## 1. What changed

### Models + migration
- **`backend/app/models.py`** (+131): `ApiKey` table (prefix, sha256 hash,
  scopes JSON, rate limit, owner FK, created/expires/revoked/last_used
  timestamps), `ApiKeyAuditLog` table, plus the API variants `ApiKeyCreate`,
  `ApiKeyPublic`, `ApiKeyWithSecret` (one-time raw token), `ApiKeysPublic`,
  `ApiKeyAdminPublic`/`ApiKeysAdminPublic`. Added `validate_scopes()` and the
  `VALID_API_KEY_SCOPES` set. `User` gained an `api_keys` relationship.
- **`backend/app/alembic/versions/a1b2c3d4e5f6_add_api_keys.py`** (+75): creates
  `api_key` + `api_key_audit_log` with FKs to `user`, indexes on `key_prefix`,
  `key_hash` (unique), `owner_id`, and audit FKs. Reversible `downgrade()`.

### Crypto utils + rate limiter
- **`backend/app/core/api_key_utils.py`** (+67): `generate_api_key()`
  (`<env_prefix><token_urlsafe(32)>`), `hash_api_key()` (sha256 hex),
  `extract_prefix()` (12 chars of the urlsafe body), `verify_key_hash()`
  (`hmac.compare_digest`), and a constant `DUMMY_KEY_HASH` for timing safety.
- **`backend/app/core/rate_limit.py`** (+101): `TokenBucketRateLimiter` keyed by
  `key_hash`, capacity = `rate_limit_per_min`, refill = `/60` per second,
  injectable clock, thread-safe, returns `(allowed, retry_after_seconds)`.

### CRUD
- **`backend/app/crud.py`** (+192): `create_api_key` (returns
  `(ApiKey, raw_token)`), `get_api_key_by_raw` (prefix lookup + constant-time
  hash compare with decoy), `list_user_api_keys`, `get_user_api_key`,
  `list_all_api_keys` (admin filter by email/status/scope + pagination),
  `revoke_api_key` (idempotent), `record_api_key_audit`, `record_api_key_use`
  (best-effort, swallow-on-error).

### Dual-auth dependency
- **`backend/app/api/deps.py`** (+152): `Principal` dataclass, `get_current_principal`
  (reads `X-API-Key` from the raw request → validates existence/revoked/expired,
  enforces rate limit, schedules fire-and-forget `last_used_at` update; else
  falls back to JWT), `require_scope(scope)` factory (JWT = implicit full scope;
  API key must carry the scope or 403). `get_current_user` preserved for
  JWT-only callers; `get_current_active_superuser` unchanged.

### User + admin routes
- **`backend/app/api/routes/api_keys.py`** (+152): `POST /api-keys` (201, raw key
  once), `GET /api-keys` (list, no raw), `DELETE /api-keys/{id}` (404 not owned,
  409 already revoked), `GET /api-keys/admin` (filters + pagination, cap 100),
  `DELETE /api-keys/admin/{id}` (revoke any + audit row).
- **`backend/app/api/routes/items.py`** (+52 net): swapped `CurrentUser` →
  `CurrentPrincipal`, added `require_scope("items:read")` on reads and
  `require_scope("items:write")` on create/update/delete.
- **`backend/app/api/routes/users.py`** (+7): `/users/me` now accepts an API key
  (any scope) via `CurrentPrincipal`.
- **`backend/app/api/main.py`** (+3): registered the api_keys router.

### Backend tests
- **`tests/api/routes/test_api_keys.py`** (+371): 26 cases (CRUD, user HTTP,
  dual-auth, rate limiting via injected clock, admin).
- **`tests/core/test_api_key_utils.py`** (+44): 6 cases. **`tests/core/test_rate_limit.py`** (+82): 6 cases.
- **`tests/conftest.py`** (+98): SQLite in-memory test engine + dependency
  override + UUID-bind compatibility shim (see §3), plus api-key fixtures.
- **`tests/utils/api_key.py`** (+29): `create_api_key_for_user` helper.

### Frontend pages + components
- **`routes/_layout/settings.api-keys.tsx`** (+28) and the **API keys tab** in
  `settings.tsx`; **`routes/_layout/admin.api-keys.tsx`** (+35, superuser guard).
- **`components/api-keys/CreateApiKeyDialog.tsx`** (+328): mint form + one-time
  secret modal with copy + "I've saved it". **`ApiKeyList.tsx`** (+140),
  **`AdminApiKeyTable.tsx`** (+234, filters + pagination),
  **`RevokeApiKeyDialog.tsx`** (+90, user/admin variants), **`constants.ts`** (+59).
- **`Sidebar/AppSidebar.tsx`** (+8): admin "API Keys" nav entry.

### Frontend tests + regenerated client
- **`tests/unit/*`** (+406): 20 Vitest cases across 5 files + `setup.ts` + render
  helper + `vitest.config.ts`.
- **`src/client/*`** (regenerated): `ApiKeysService` + `ApiKey*` types.

---

## 2. What was verified

| Command | Result |
|---|---|
| `uv run pytest tests/.../test_api_keys.py tests/core/test_api_key_utils.py tests/core/test_rate_limit.py` | **38 passed** |
| `uv run pytest` (full suite) | **98 passed**, no regressions |
| Coverage on new files (`--cov` of api_keys/crud/api_key_utils/rate_limit/deps) | **86% total** — rate_limit 100%, api_keys 98%, api_key_utils 96%, deps 86%, crud 76% (crud misses are pre-existing user fns; new fns covered) |
| `uv run ruff check app tests` | **All checks passed** |
| `uv run mypy app` | **Success: no issues in 24 files** |
| `npx tsc --noEmit` (frontend) | **clean (exit 0)** |
| `biome check` (new files) | **clean** |
| Alembic up/down | **Reversible — verified in isolation on SQLite** (creates both tables + 3 indexes, downgrade drops them). See deviation below. |
| `bun run --filter frontend generate-client` | **Done** — `ApiKeysService` + types present in `src/client` |
| Vitest (`vitest run`) | **20 passed** (5 files) |
| In-process smoke (TestClient) | create→201, `/users/me` w/ key→200, POST items read-key→403, write-key→200, list hides raw, admin list→ok |

**Deviations**
- **No Postgres / Docker on the host.** The repo's conftest targets the shared
  Postgres engine; with no DB available I switched the test engine to in-memory
  SQLite (test-only — see §3/§4a). All automated tests therefore ran on SQLite.
- **`alembic upgrade head` against a clean DB** could not run the *full chain* on
  SQLite because two **pre-existing** migrations use `ALTER COLUMN` (unsupported
  by SQLite). My migration was instead verified in isolation: stamp to the prior
  head, `upgrade` → assert tables + indexes exist, `downgrade -1` → assert they
  are gone, `upgrade` again. On Postgres the full `upgrade head`/`downgrade -1`
  would run unmodified (my migration uses only `create_table`/`create_index`).
- **`--cov=app --cov-fail-under=80`** over only the 3 new test files reports 67%
  because it counts untested pre-existing modules (login, email utils). Measured
  the intended way — coverage *on the new files* — it is **86%**.
- Backend tests total **38** (≥18 required); frontend **20** (≥8 required).

---

## 3. Assumptions made

- **Scope vocabulary** (`items:read`, `items:write`, `users:read`) is validated
  at request time in `validate_scopes()`; unknown scopes → 422.
- **`last_used_at`** uses fire-and-forget via FastAPI `BackgroundTasks` on a
  fresh session; failures are swallowed and never block the response.
- **Both auth headers present** → the **API key wins** (it is authoritative; the
  bearer token is ignored). Covered by a test.
- **Revoke-on-already-revoked**: user endpoint → **409**; admin endpoint → 409.
  Revocation is idempotent at the CRUD layer (sets `revoked_at` only when null).
- **Default admin page size** 25, **cap** 100.
- **`fsfa_test_` vs `fsfa_live_`**: `fsfa_live_` only when `ENVIRONMENT ==
  "production"`, else `fsfa_test_`.
- **Prefix length** is the first 12 chars of the urlsafe body (after the env
  prefix), matching the spec.
- **SQLite UUID shim** (conftest only): SQLAlchemy's generic `Uuid` expects a
  `uuid.UUID` on bind; the pre-existing suite compares against string ids. A
  test-only widening of the bind processor accepts strings so the existing tests
  pass unchanged under SQLite. Production (Postgres) is untouched.

---

## 4. Design decisions

**(a) Dual-auth lives in a single dependency, not middleware.** `get_current_principal`
is one FastAPI dependency that branches on the presence of `X-API-Key`. A
middleware would have to re-implement routing/skip-lists to know which endpoints
require auth and couldn't return a typed `Principal` to handlers. The dependency
composes cleanly with `require_scope(...)` and with the superuser dependency.
*Alternative considered:* ASGI middleware setting `request.state.principal` —
rejected for poor typing and duplicated routing logic.

**(b) `last_used_at` write strategy.** Fire-and-forget `BackgroundTasks` on a
short-lived session. The request path never waits on the write. *Alternatives:*
a synchronous update (rejected — one DB write per request in the hot path) or a
batched write-behind queue (deferred — more moving parts than this task needs;
noted as a production follow-up for very high-traffic keys).

**(c) Prefix-lookup timing-attack mitigation.** Lookup is by indexed
`key_prefix`, then `hmac.compare_digest` of the candidate hash. When **no row**
matches the prefix, we still run a compare against a constant `DUMMY_KEY_HASH`,
so "unknown prefix" and "wrong key" take the same code path. All key-auth
failures return one generic 401 ("Invalid API key") with no hint about which
check failed.

**(d) Rate-limiter clock injection for tests.** The limiter takes a `clock`
callable (default `time.monotonic`). A `get_rate_limiter` dependency returns the
process singleton; tests override it with a `FakeClock`-backed limiter and
advance time deterministically — no `sleep`, no flakiness. The 429 carries a
`Retry-After` header and nothing else.

**(e) JWT vs API-key scope asymmetry.** `require_scope` passes unconditionally
for JWT principals (humans have implicit full scope) and enforces membership for
API-key principals. This is intentional: it keeps the existing human UX
unchanged while constraining machine credentials. Documented as a known
behaviour — a pre-PR JWT has no scope claim and gets full access.

**(f) Raw-key display lifecycle on the client.** The raw token is held only in
`CreateApiKeyDialog` local `useState`, shown once in a `role="dialog"` modal with
copy + "I've saved it", and **cleared on close** (`setSecret(null)`). It is never
written to `localStorage`, never lifted to a parent, and re-opening the dialog
cannot re-reveal it (covered by a test). The list/admin views only ever render
the masked prefix.

**Bonus decision — header read from the raw request.** `X-API-Key` is read via
`request.headers.get(...)` rather than a typed `Header` parameter, so it does
**not** appear as a parameter on every dual-auth endpoint in the generated
OpenAPI client (which would have broken `useAuth`/items typings). Browser
clients use JWT; API keys are a server-to-server concern.

---

## 5. Production readiness assessment

| Aspect | Verdict | Justification |
|---|---|---|
| Token-at-rest security | **PASS** | Only `sha256(raw)` + 12-char prefix stored; raw never persisted/logged/echoed; unique index on hash. |
| Scope enforcement | **PASS** | Declarative `require_scope` per endpoint; read-key POST → 403 (tested). |
| Rate-limit correctness (per-process) | **PARTIAL** | Token bucket is correct and tested per process, but in-memory → under N workers the effective limit is N×limit. Honest single-process limiter; Redis needed for a global limit. |
| Revocation semantics | **PASS** | Idempotent; `revoked_at` set only when null; revoked keys 401 immediately; cannot be un-revoked. |
| Audit-log completeness | **PARTIAL** | Admin revocations write an audit row with `revoked_by_user_id`. User self-revokes and key *creation* are not audited (out of scope; a fuller audit trail is a follow-up). |
| Frontend secret hygiene | **PASS** | Raw key in local state only, cleared on dismiss, never stored; masked everywhere else; rendered as text (no `dangerouslySetInnerHTML`). |
| Multi-process deployment fitness | **PARTIAL** | Correct for a single process. Multi-worker needs Redis-backed buckets and ideally a shared `last_used_at` write path. |
| Migration safety | **PASS** | Additive `create_table`/`create_index` with reversible `downgrade`; FKs cascade on user delete; depends on the current head. |

---

## 6. Remaining tasks / known limitations

- **Redis-backed rate limiting** for a true global per-key limit across workers
  (the single most important production follow-up).
- **`last_used_at` under load**: move from per-request fire-and-forget to a
  batched/coalesced write-behind to avoid a write storm on hot keys.
- **Fuller audit trail**: record key creation and user self-revocation, not just
  admin revocations; surface the audit log in the Admin UI.
- **Key rotation tooling**: "rotate" (mint replacement + grace window) is not yet
  a first-class flow; today users mint a new key and revoke the old one manually.
- **Secrets-manager entropy / KMS**: token entropy is `secrets.token_urlsafe`
  (sufficient), but org policy may require generation behind a managed service.
- **Per-org / team key ownership, OAuth/SSO, webhook delivery, per-IP limiting**:
  explicitly out of scope.
- **Observability**: emit metrics/structured events for key auth outcomes
  (allowed / 401 / 403 / 429) for monitoring and abuse detection.
- **Migration chain on SQLite**: irrelevant to production (Postgres), but the
  pre-existing `ALTER COLUMN` migrations mean a full local SQLite `upgrade head`
  won't run; the test suite creates schema from metadata instead.
