# Django Wallet-Based Per-Minute Session Billing

Backend for prepaid 1:1 consultation sessions.

Users keep money in a wallet, create a session with a provider, and get charged
per **completed** minute while the session is `in_progress`. If the wallet
cannot cover the next minute, the system ends the session.

**Stack:** Django 5.2 + Django REST Framework + SQLite locally (Postgres-ready)

---

## Prerequisites

- Python 3.12+
- pip
- (Optional) PostgreSQL if you want to use Postgres instead of SQLite

---

## Setup (fresh clone — 3 commands)

```bash
python -m venv .venv
```

Activate the venv:

```bash
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Then:

```bash
pip install -r requirements.txt
python manage.py migrate
```

Optional demo accounts:

```bash
python manage.py seed_demo
```

---

## Run the server

```bash
python manage.py runserver
```

Base URL: `http://127.0.0.1:8000/`

Auth header for protected routes:

```text
Authorization: Token <token>
```

Webhook header for recharge callback:

```text
X-Webhook-Secret: dev-webhook-secret
```

---

## Run tests

```bash
# all tests
python manage.py test

# one app
python manage.py test wallet
python manage.py test consultations

# single test example
python manage.py test consultations.tests.test_billing.BillingServiceTests.test_happy_path_bills_two_minutes_then_end
```

Also:

```bash
python manage.py check
```

---

## API endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/auth/register/` | Public | Register USER/PROVIDER, returns token |
| `POST` | `/api/auth/login/` | Public | Login, returns token |
| `GET` | `/api/wallet/` | USER token | Current balance |
| `POST` | `/api/wallet/recharge/` | USER token | Start pending recharge `{amount}` |
| `POST` | `/api/wallet/recharge/callback/` | `X-Webhook-Secret` | Complete recharge `{reference,status}` |
| `POST` | `/api/sessions/` | USER token | Create session (`unassigned`) |
| `GET` | `/api/sessions/` | Token | List own sessions |
| `GET` | `/api/sessions/{id}/` | user or provider | Session detail |
| `POST` | `/api/sessions/{id}/assign/` | session USER | `{provider_id}` |
| `POST` | `/api/sessions/{id}/accept/` | assigned PROVIDER | Accept |
| `POST` | `/api/sessions/{id}/start/` | session USER | Start (needs ≥ 5× rate) |
| `POST` | `/api/sessions/{id}/bill/` | user or provider | Bill completed minutes |
| `POST` | `/api/sessions/{id}/end/` | user or provider | End session |
| `POST` | `/api/sessions/{id}/cancel/` | session USER | Cancel before start |

Full walkthrough with copy-paste commands: [docs/api_demo.md](docs/api_demo.md)

---

## Database note (SQLite vs Postgres)

Default is **SQLite** (`db.sqlite3`) for easy local runs:

```python
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}
```

To use Postgres, change `config/settings.py` to something like:

```python
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "wallet_billing",
        "USER": "postgres",
        "PASSWORD": "postgres",
        "HOST": "127.0.0.1",
        "PORT": "5432",
    }
}
```

Constraints used here (check / unique / partial unique) are Postgres-compatible.
Install a Postgres driver (e.g. `psycopg[binary]`) if you switch.

---

## Diagrams

State machine + ER diagram live in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Session lifecycle (short):

```mermaid
stateDiagram-v2
    [*] --> unassigned: create
    unassigned --> assigned: assign provider
    assigned --> accepted_by_provider: provider accepts
    accepted_by_provider --> in_progress: user starts
    in_progress --> completed: user/provider/system end
    unassigned --> cancelled: cancel
    assigned --> cancelled: cancel
    accepted_by_provider --> cancelled: cancel
```

---

## Key implementation decisions

1. **Services layer** — Money and state rules live in `wallet/services.py` and
   `consultations/services.py`. Views only validate input, call a service, and
   return JSON.
2. **Row locking** — Balance and session updates use `transaction.atomic()` +
   `select_for_update()` so two requests cannot corrupt wallet/session state.
3. **Idempotent recharge** — Same successful callback credits once. Ledger unique
   `(type, reference)` is a second safety net.
4. **Idempotent billing** — Each minute uses ledger reference
   `"{session_id}:{minute_number}"`. Calling bill twice for the same minute does
   not double-charge.
5. **Completed-minute billing** — Only whole minutes after `started_at` are
   charged (`floor(elapsed_seconds / 60)`).
6. **Rate frozen at start** — `rate_per_minute` is stored on the session; later
   settings changes do not affect it.
7. **Injectable `now`** — Service functions accept optional `now` so tests can
   fake time without sleeping.
8. **DB constraints as safety nets** — `balance >= 0`, one `in_progress` session
   per user, unique ledger `(type, reference)`.

---

## Known limitations / what I'd do in production

- Billing is synchronous (`POST /bill/`). Production would use Celery Beat / a
  worker to tick active sessions.
- Webhook auth is a shared secret header. Production needs signed webhooks,
  replay protection, and HTTPS-only endpoints.
- Concurrency is tested logically with locks; heavy race tests should run on
  Postgres, not only SQLite.
- No real payment gateway, chat, or WebRTC (out of scope for the assignment).

---

## Project map

| Path | Role |
|------|------|
| `config/` | Settings, root URLs |
| `accounts/` | Custom user, register/login, role permissions |
| `wallet/` | Wallet, recharge, ledger, debit |
| `consultations/` | Session state machine + billing |
| `docs/` | Architecture, walkthroughs, API demo, checklist |

---

## Assignment requirement checklist

See [docs/REQUIREMENTS_CHECKLIST.md](docs/REQUIREMENTS_CHECKLIST.md).

---

## AI tools disclosure

I used Cursor / AI coding assistance while building this assignment (scaffolding,
boilerplate, and drafting). I reviewed the design and code, and I can explain
the state machine, wallet integrity, billing, and tests myself.
