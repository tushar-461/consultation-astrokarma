# Progress log

Living changelog of what has been built so far. Updated as each phase lands.

---

## Phase 1 — Project skeleton & architecture (current)

**Status:** complete  
**Scope:** scaffolding only — no wallet/billing business logic yet.

### What was created

1. **Django project `config`** with apps `accounts`, `wallet`, `consultations`  
   - Avoided naming an app `sessions` (clashes with `django.contrib.sessions`).

2. **Dependencies** (`requirements.txt`)
   - Django 5.x, djangorestframework
   - Auth choice: **DRF TokenAuthentication** (simpler than JWT for this assignment)

3. **Settings** (`config/settings.py`)
   - Registered `rest_framework`, `rest_framework.authtoken`, and the three local apps
   - `AUTH_USER_MODEL = "accounts.User"` set before any migrations
   - `SESSION_RATE_PER_MINUTE = Decimal("50.00")` and `SESSION_MIN_BALANCE_MINUTES = 5`
   - SQLite DB (constraint definitions are Postgres-compatible)

4. **`accounts` app**
   - Custom `User(AbstractUser)` with `role`: `USER` | `PROVIDER`
   - `POST /api/auth/register/` and `POST /api/auth/login/` returning `{ token, user }`
   - Permission classes `IsUser` / `IsProvider`
   - Admin wired with role field

5. **`wallet` models** (+ empty `services.py`)
   - `Wallet`: OneToOne user, `balance` Decimal(12,2), CheckConstraint `balance >= 0`
   - `RechargeTransaction`: user, amount, unique `reference`, status pending/success/failed, timestamps
   - `WalletLedger`: signed amount, type RECHARGE/SESSION_CHARGE, reference, balance_after; UniqueConstraint `(type, reference)` for idempotency

6. **`consultations` models** (+ empty `services.py`)
   - `ConsultationSession` with full status enum including `cancelled`
   - FKs: user (required), provider (nullable)
   - `rate_per_minute`, `started_at`/`ended_at`, `billed_minutes`, `total_billed`
   - `ended_by` / `end_reason` for audit of how a session finished
   - Partial UniqueConstraint: at most one `in_progress` session per user

7. **Docs**
   - `docs/ARCHITECTURE.md` — Mermaid state diagram, ER diagram, design decisions
   - `README.md` — Setup / Run / Test / API list / Design decisions / AI disclosure
   - This progress file

8. **Verification**
   - `makemigrations` + `migrate` applied (accounts, wallet, consultations + authtoken)
   - `manage.py check` — no issues
   - Models import + constraints present (`wallet_balance_non_negative`, `wallet_ledger_unique_type_reference`, `one_in_progress_session_per_user`)
   - Smoke test: `POST /api/auth/register/` → 201 + token; `POST /api/auth/login/` → 200 + token; PROVIDER role works
   - `ALLOWED_HOSTS` includes `localhost`, `127.0.0.1`, `testserver` for local/dev

### Intentionally not done yet

- Recharge initiate/callback APIs and credit logic
- Session create/assign/accept/start/end/billing APIs
- Wallet debit on billing + insufficient-balance auto-end
- Service-layer implementations and the six required test scenarios

### Next phase (planned)

Implement services + API endpoints for wallet recharge (idempotent callback) and consultation lifecycle + per-minute billing, then the required test suite.
