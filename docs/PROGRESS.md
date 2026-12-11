# Progress & how to read this project

Use this file as a study guide. It explains what exists, why it is there, and
which commands to run.

---

## Where things stand

**Step 1 (done):** project skeleton, auth, models, docs  
**Step 2 (done):** full wallet module (services + APIs + tests)  
**Still open:** consultation session APIs + billing + remaining assignment tests

---

## Commands you will use often

```bash
# activate env (Windows)
.\.venv\Scripts\Activate.ps1

# install deps (first time / after requirements change)
pip install -r requirements.txt

# apply DB changes
python manage.py migrate

# start server
python manage.py runserver

# create new migrations after model edits
python manage.py makemigrations

# run checks
python manage.py check

# run all tests
python manage.py test

# run wallet tests only
python manage.py test wallet
```

Create a superuser later if you want Django admin:

```bash
python manage.py createsuperuser
```

Admin: `http://127.0.0.1:8000/admin/`

---

## Suggested reading order

1. `Assignment.md` — what the evaluator expects
2. `README.md` — setup + run + current APIs
3. This file — what was built and why
4. `docs/WALLET_WALKTHROUGH.md` — **best study file for wallet** (code + flows + curl plan)
5. `docs/ARCHITECTURE.md` — state machine + tables + design notes
6. Code in this order:
   - `config/settings.py` (apps, auth, rate, `WEBHOOK_SECRET`, SQLite)
   - `accounts/` (user + register/login)
   - `wallet/models.py`
   - `wallet/services.py` ← main money logic
   - `wallet/views.py` ← thin HTTP wrappers
   - `wallet/tests.py`
   - `consultations/models.py` (session APIs still TODO)

---

## Step 1 — skeleton (done)

- Django project `config`, apps `accounts`, `wallet`, `consultations`
- Custom user with `USER` / `PROVIDER`
- Token auth register/login
- Wallet + recharge + ledger models, consultation session model
- Empty consultation services for later

---

## Step 2 — wallet module (done)

### What was added
- `wallet/services.py`
  - `get_or_create_wallet`
  - `initiate_recharge` (amount > 0, unique reference, status=pending)
  - `complete_recharge_callback` (idempotent success, failed path, conflicts → error)
  - `debit_wallet` (used later by session billing; never goes negative)
- Exceptions: `InsufficientBalance`, `InvalidRecharge`
- APIs:
  - `GET /api/wallet/`
  - `POST /api/wallet/recharge/`
  - `POST /api/wallet/recharge/callback/`
- Callback auth: header `X-Webhook-Secret` must match `settings.WEBHOOK_SECRET`
  (not user token — this is meant to look like a payment webhook)
- Tests in `wallet/tests.py` (15 passing), including duplicate callback

### How recharge works (easy explanation)

1. User calls `/recharge/` with an amount → we save a **pending** row and return a
   `reference`.
2. Mock gateway calls `/recharge/callback/` with that reference + `success` or
   `failed`.
3. On first `success`: add money to the wallet and write one ledger row.
4. If the same `success` comes again: return 200, **do not** add money again.
5. If it was already `failed` and then `success` arrives: return 400.

### How to try it after `runserver`

1. Register a USER and copy the token
2. `POST /api/wallet/recharge/` with `{"amount": "500.00"}` and the token
3. Copy `reference` from the response
4. `POST /api/wallet/recharge/callback/` with header
   `X-Webhook-Secret: dev-webhook-secret` and body
   `{"reference": "...", "status": "success"}`
5. `GET /api/wallet/` → balance should be `500.00`
6. Call the callback again → balance still `500.00`

---

## Still to do (next steps)

1. Session APIs: create → assign → accept → start → end → bill
2. Auto-end when balance cannot cover the next minute
3. Remaining assignment tests (happy path session, invalid transition, balance
   runs out during billing, duplicate billing)

---

## How to explain this in one minute

> Users have a prepaid wallet. They create a consultation session with a
> provider. After the provider accepts, the user can start the session if they
> have enough balance (5 minutes worth). While it runs, we charge completed
> minutes from the wallet. Same recharge or same minute cannot be applied twice.
> If money runs out mid-session, the system ends it and records the reason.
