# Architecture

## Session lifecycle (state machine)

```mermaid
stateDiagram-v2
    [*] --> unassigned: create session

    unassigned --> assigned: assign provider
    unassigned --> cancelled: cancel (user/system)

    assigned --> accepted_by_provider: provider accepts
    assigned --> cancelled: cancel (user/provider/system)

    accepted_by_provider --> in_progress: user starts\n(min balance = 5 × rate)
    accepted_by_provider --> cancelled: cancel (user/provider/system)

    in_progress --> completed: user ends
    in_progress --> completed: provider ends
    in_progress --> completed: system ends\n(insufficient_balance)

    completed --> [*]
    cancelled --> [*]
```

Invalid transitions (e.g. end before start) must be rejected with HTTP 400.

## Entity-relationship diagram

```mermaid
erDiagram
    User ||--|| Wallet : has
    User ||--o{ RechargeTransaction : initiates
    User ||--o{ ConsultationSession : "books (as user)"
    User ||--o{ ConsultationSession : "serves (as provider)"
    Wallet ||--o{ WalletLedger : records

    User {
        int id PK
        string username
        string role "USER | PROVIDER"
    }

    Wallet {
        int id PK
        int user_id FK
        decimal balance ">= 0"
    }

    RechargeTransaction {
        int id PK
        int user_id FK
        decimal amount
        string reference UK
        string status "pending|success|failed"
        datetime created_at
        datetime completed_at
    }

    WalletLedger {
        int id PK
        int wallet_id FK
        decimal amount "signed"
        string type "RECHARGE|SESSION_CHARGE"
        string reference
        decimal balance_after
        datetime created_at
    }

    ConsultationSession {
        int id PK
        int user_id FK
        int provider_id FK "nullable"
        string status
        decimal rate_per_minute "frozen at start"
        datetime started_at
        datetime ended_at
        int billed_minutes
        decimal total_billed
        string ended_by "user|provider|system"
        string end_reason
        datetime created_at
    }
```

Constraints of note:
- `Wallet.balance >= 0` (CheckConstraint)
- `UniqueConstraint(type, reference)` on `WalletLedger` (idempotency)
- Partial `UniqueConstraint(user)` where `status='in_progress'` on `ConsultationSession`

## Design decisions

### Services layer
Business logic will live in `wallet/services.py` and `consultations/services.py`, not in views or models. Views stay thin (validate input → call service → serialize response). Models hold data and constraints only. This keeps state-machine rules, billing, and wallet mutations testable without HTTP.

### Row locking with `select_for_update`
Wallet balance updates and session billing must be atomic under concurrency. Services will lock the relevant `Wallet` (and session) rows inside `transaction.atomic()` using `select_for_update()` before reading balance / writing ledger / updating status. This prevents race conditions such as two billing ticks or a recharge callback racing with a debit.

### Idempotency strategy

**Recharge:** `RechargeTransaction.reference` is unique. On a successful mock callback, credit the wallet only if status transitions from `pending` → `success`. Duplicate callbacks for an already-successful reference return the existing result and do not create a second ledger credit. Ledger entries use `(type=RECHARGE, reference=<recharge_ref>)` with a UniqueConstraint so a double-write is rejected at the DB layer.

**Billing:** Each billable minute is keyed as `reference = "{session_id}:{minute_number}"` with `type=SESSION_CHARGE`. The UniqueConstraint on `(type, reference)` ensures the same minute cannot be charged twice, even if billing is triggered repeatedly.

### Billing formula (completed minutes)
Billable minutes = floor of elapsed time since `started_at` in whole completed minutes (not a partial current minute until it completes). Charge = `billed_minutes_delta × rate_per_minute`. Track `billed_minutes` and `total_billed` on the session so incremental ticks only charge the unbilled delta.

### Rate frozen at start
`rate_per_minute` is copied from `settings.SESSION_RATE_PER_MINUTE` when the session is created (and treated as authoritative once the session enters `in_progress`). Changing the global setting later must not affect an active or historical session.

### Injectable `now` for testability
Session start/end and billing duration calculations will accept an optional `now: datetime` (defaulting to `timezone.now()`). Tests can pass a fixed clock to assert minute boundaries without sleeping or mocking the entire timezone module.
