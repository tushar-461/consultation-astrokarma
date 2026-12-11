# Django Wallet-Based Per-Minute Session Billing

Small backend for 1:1 paid consultation sessions.

Users keep money in a prepaid wallet. A session moves through clear states
(assign → accept → start → end). While the session is running, the wallet is
charged per completed minute. If the balance cannot cover the next minute, the
system ends the session.

**Stack:** Django 5, Django REST Framework, SQLite (works with Postgres too)

---

## How to set up

```bash
python -m venv .venv

# Windows
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
```

## How to run

```bash
python manage.py runserver
```

Server: `http://127.0.0.1:8000/`

For protected APIs, send:

```
Authorization: Token <your-token>
```

## How to test

```bash
# all tests
python manage.py test

# wallet only
python manage.py test wallet
```

## Quick map of the project

| Folder | What it does |
|--------|----------------|
| `config/` | Django settings, root URLs |
| `accounts/` | Custom user (USER / PROVIDER), register, login, permissions |
| `wallet/` | Balance, recharge, callback, debit helpers in `services.py` |
| `consultations/` | Session model and state machine (logic goes in `services.py`) |
| `docs/` | Architecture notes and step-by-step progress |

If you are new to this repo, start with `docs/PROGRESS.md` (what was built and why),
then `docs/ARCHITECTURE.md` (state machine + ER diagram).

## APIs so far

| Method | Path | Who | What |
|--------|------|-----|------|
| `POST` | `/api/auth/register/` | Anyone | Create user/provider, get a token |
| `POST` | `/api/auth/login/` | Anyone | Login, get a token |
| `GET` | `/api/wallet/` | USER + token | Current balance |
| `POST` | `/api/wallet/recharge/` | USER + token | Start pending recharge `{amount}` |
| `POST` | `/api/wallet/recharge/callback/` | Webhook secret | Complete recharge `{reference, status}` |
| — | `/api/consultations/*` | — | Not wired yet |

### Wallet recharge callback auth

This is a mock payment webhook. It does **not** use the user token.

Send header:

```
X-Webhook-Secret: dev-webhook-secret
```

Value comes from `WEBHOOK_SECRET` in `config/settings.py`.

### Register

```json
{
  "username": "alice",
  "email": "alice@example.com",
  "password": "secret123",
  "role": "USER"
}
```

`role` can be `USER` or `PROVIDER`.

### Login

```json
{
  "username": "alice",
  "password": "secret123"
}
```

### Try it with curl

```bash
# register
curl -X POST http://127.0.0.1:8000/api/auth/register/ ^
  -H "Content-Type: application/json" ^
  -d "{\"username\":\"alice\",\"password\":\"secret123\",\"role\":\"USER\"}"

# login
curl -X POST http://127.0.0.1:8000/api/auth/login/ ^
  -H "Content-Type: application/json" ^
  -d "{\"username\":\"alice\",\"password\":\"secret123\"}"

# balance (replace TOKEN)
curl http://127.0.0.1:8000/api/wallet/ ^
  -H "Authorization: Token TOKEN"

# start recharge
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/ ^
  -H "Authorization: Token TOKEN" ^
  -H "Content-Type: application/json" ^
  -d "{\"amount\":\"500.00\"}"

# mock payment success (replace REFERENCE)
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/callback/ ^
  -H "X-Webhook-Secret: dev-webhook-secret" ^
  -H "Content-Type: application/json" ^
  -d "{\"reference\":\"REFERENCE\",\"status\":\"success\"}"
```

On macOS/Linux, use `\` instead of `^` for line breaks.

## Design notes

Short write-up of the main choices is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md):

- session states (including cancel)
- tables and how they connect
- why services / row locks / idempotency / frozen rate / testable clock

## Tools used

I used Cursor while working on this assignment for setup help and drafting code.
I reviewed and own the design and implementation.
