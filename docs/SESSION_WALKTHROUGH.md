# Session state machine walkthrough

Study notes for the consultation session APIs. Open the listed files while you
read. Data is still in local **SQLite** (`db.sqlite3`), not Postgres.

---

## 0. Run the project

```powershell
cd C:\Users\RAJESH\Desktop\wallet-based-billing
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py runserver
```

Server: `http://127.0.0.1:8000/`

### Run session tests

```powershell
python manage.py test consultations
# or only state machine tests:
python manage.py test consultations.tests.test_state_machine
```

---

## 1. APIs built so far (total)

| Area | Count | Paths |
|------|-------|-------|
| Auth | 2 | `/api/auth/register/`, `/api/auth/login/` |
| Wallet | 3 | `/api/wallet/`, `/api/wallet/recharge/`, `/api/wallet/recharge/callback/` |
| Sessions | 7 | list/create, detail, assign, accept, start, end, cancel |
| **Total working** | **12** | consultations billing tick API still TODO |

### Session endpoints

| Method | Path | Who |
|--------|------|-----|
| `POST` | `/api/sessions/` | USER — create (status `unassigned`) |
| `GET` | `/api/sessions/` | logged-in — list own sessions |
| `GET` | `/api/sessions/{id}/` | session user or assigned provider |
| `POST` | `/api/sessions/{id}/assign/` | session USER — body `{ "provider_id": N }` |
| `POST` | `/api/sessions/{id}/accept/` | assigned PROVIDER |
| `POST` | `/api/sessions/{id}/start/` | session USER |
| `POST` | `/api/sessions/{id}/end/` | session USER or assigned PROVIDER |
| `POST` | `/api/sessions/{id}/cancel/` | session USER (before start) |

URL mount in `config/urls.py`:

```python
path("api/sessions/", include("consultations.urls")),
```

(App folder is still named `consultations` so it does not clash with
`django.contrib.sessions`.)

---

## 2. State machine (`TRANSITIONS`)

Open: `consultations/services.py`

```python
TRANSITIONS = {
    "unassigned": {"assigned", "cancelled"},
    "assigned": {"accepted_by_provider", "cancelled"},
    "accepted_by_provider": {"in_progress", "cancelled"},
    "in_progress": {"completed"},
    "completed": set(),
    "cancelled": set(),
}
```

Happy path:

```
create → assign → accept → start → end
```

Cancel is allowed only before `in_progress`.

Invalid moves raise `InvalidStateTransition` → API **400**, for example:

```text
Cannot end session: current status is 'accepted_by_provider', expected 'in_progress'.
```

Every changing service uses:

```python
@transaction.atomic
# ...
session = ConsultationSession.objects.select_for_update().get(pk=session_id)
```

**Why?** Two requests ending/starting the same session at once should not both
succeed with conflicting status writes.

---

## 3. Important start rules

Open `start_session` in `consultations/services.py`.

1. Caller must be the session's user
2. Status must be `accepted_by_provider`
3. Wallet balance must be `>= 5 * rate_per_minute`  
   (with rate ₹50 → need ₹250)
4. User cannot already have another `in_progress` session  
   (Python check + DB partial unique constraint)
5. On start: `started_at = now`, freeze `rate_per_minute`, `billed_minutes = 0`

```python
min_balance = Decimal(settings.SESSION_MIN_BALANCE_MINUTES) * session.rate_per_minute
if wallet.balance < min_balance:
    raise InsufficientBalanceToStart(
        f"Insufficient balance to start (need ₹{min_balance})."
    )
```

`now` is injectable for tests:

```python
def start_session(..., now: datetime | None = None):
    now = now if now is not None else timezone.now()
```

---

## 4. End rules + billing hook

`end_session`:

1. Caller is session user **or** assigned provider
2. Status must be `in_progress`
3. Calls `bill_session(session, now=now)` — **hook for next step** (currently no-op)
4. Sets `completed`, `ended_at`, `ended_by` (`user` / `provider`), `end_reason`

```python
def bill_session(session, now=None):
    """
    BILLING HOOK (next step).
    Final / periodic per-minute billing will live here.
    For now this is intentionally a no-op ...
    """
    return None
```

---

## 5. Who can assign?

`POST /api/sessions/{id}/assign/` with `{ "provider_id": <id> }`

- Allowed: the **session's USER**
- `provider_id` must be a user with role `PROVIDER`
- Documented in the view docstring and this file

This is not auto-assign; the client picks a provider id.

---

## 6. File map (read in this order)

1. `consultations/models.py` — fields + one-in-progress constraint
2. `consultations/exceptions.py` — InvalidStateTransition, etc.
3. `consultations/services.py` — TRANSITIONS + all actions
4. `consultations/serializers.py`
5. `consultations/views.py` — thin HTTP wrappers
6. `consultations/urls.py`
7. `consultations/tests/test_state_machine.py`

---

## 7. Manual curl plan

Use a second PowerShell while `runserver` is up.

### A. Register USER + PROVIDER

```powershell
curl -X POST http://127.0.0.1:8000/api/auth/register/ `
  -H "Content-Type: application/json" `
  -d "{\"username\":\"alice\",\"password\":\"secret123\",\"role\":\"USER\"}"

curl -X POST http://127.0.0.1:8000/api/auth/register/ `
  -H "Content-Type: application/json" `
  -d "{\"username\":\"doc\",\"password\":\"secret123\",\"role\":\"PROVIDER\"}"
```

Save both tokens. Note the provider's `user.id` from the register response
(or login and check admin later). You need `provider_id` as a number.

### B. Put money in the wallet (need ≥ ₹250 to start)

```powershell
# start recharge
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/ `
  -H "Authorization: Token USER_TOKEN" `
  -H "Content-Type: application/json" `
  -d "{\"amount\":\"500.00\"}"

# complete callback (copy reference)
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/callback/ `
  -H "X-Webhook-Secret: dev-webhook-secret" `
  -H "Content-Type: application/json" `
  -d "{\"reference\":\"REFERENCE\",\"status\":\"success\"}"
```

### C. Happy path session

```powershell
# 1 create
curl -X POST http://127.0.0.1:8000/api/sessions/ `
  -H "Authorization: Token USER_TOKEN"

# 2 assign (replace SESSION_ID and PROVIDER_ID)
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/assign/ `
  -H "Authorization: Token USER_TOKEN" `
  -H "Content-Type: application/json" `
  -d "{\"provider_id\":PROVIDER_ID}"

# 3 accept (provider token)
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/accept/ `
  -H "Authorization: Token PROVIDER_TOKEN"

# 4 start (user)
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/start/ `
  -H "Authorization: Token USER_TOKEN"

# 5 end (user or provider)
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/end/ `
  -H "Authorization: Token USER_TOKEN"
```

Expected statuses along the way:

`unassigned` → `assigned` → `accepted_by_provider` → `in_progress` → `completed`

### D. Invalid transition (end before start)

After accept, call end **without** start → expect **400** with message about
`accepted_by_provider` / `in_progress`.

### E. Insufficient balance

Use a new user with balance `0` (or only recharge ₹100), accept a session, then
start → expect **400** `Insufficient balance to start (need ₹250.00)`.

### F. Wrong role

Call accept with a different provider's token → **403**.  
Call start with provider token → **403**.

### G. Second in_progress

Start one session, create/assign/accept another for the same user, try start
again → **400** already have an in_progress session.

---

## 8. What is NOT done yet

- Per-minute billing tick API / real `bill_session` charges
- System auto-end on insufficient balance during billing
- Assignment auto-matching (currently manual `provider_id`)

Those come in the next billing step.

---

## 9. One-minute explanation

> A session moves through fixed statuses. Only allowed moves in `TRANSITIONS`
> work; anything else is HTTP 400. The user creates and assigns a provider; the
> provider accepts; the user starts only if wallet has at least 5 minutes of
> balance and no other active session. End is allowed only from in_progress.
> Rate is copied onto the session and stays fixed after start. Billing will
> hook into `bill_session` next.
