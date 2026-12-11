# Django Wallet-Based Per-Minute Session Billing

Backend for prepaid wallet consultations with a session state machine and per-minute billing.

**Stack:** Django 5 + Django REST Framework + SQLite (Postgres-compatible schema/constraints)

---

## Setup

```bash
python -m venv .venv

# Windows
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
```

## Run

```bash
python manage.py runserver
```

API base: `http://127.0.0.1:8000/`

Auth header: `Authorization: Token <token>`

## Test

```bash
python manage.py test
```

*(Business-logic tests will be added with the service implementations.)*

## API list

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/auth/register/` | Public | Register USER or PROVIDER; returns token |
| `POST` | `/api/auth/login/` | Public | Login; returns token |
| — | `/api/wallet/*` | — | *Placeholder — recharge / balance (TBD)* |
| — | `/api/consultations/*` | — | *Placeholder — session lifecycle / billing (TBD)* |

### Register body

```json
{
  "username": "alice",
  "email": "alice@example.com",
  "password": "secret123",
  "role": "USER"
}
```

`role` is `USER` or `PROVIDER`.

### Login body

```json
{
  "username": "alice",
  "password": "secret123"
}
```

## Design decisions

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for:

- Session state diagram (including cancelled path)
- ER diagram
- Services layer, `select_for_update`, idempotency, billing formula, frozen rate, injectable `now`

## AI usage disclosure

This project was developed with assistance from **Cursor / AI coding tools**. Core design choices (state machine, wallet constraints, idempotent ledger, services layer) were directed by the assignment requirements; AI was used to scaffold the project structure, models, docs, and boilerplate. The author remains responsible for understanding and defending the implementation.
