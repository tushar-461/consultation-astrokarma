# Architecture notes

Plain notes on how the system is meant to work. Keep this short so it is easy
to explain in a viva or walkthrough.

## Session states

A session should only move forward along allowed paths. Anything else returns 400.

```mermaid
stateDiagram-v2
    [*] --> unassigned: create session

    unassigned --> assigned: assign provider
    unassigned --> cancelled: cancel

    assigned --> accepted_by_provider: provider accepts
    assigned --> cancelled: cancel

    accepted_by_provider --> in_progress: user starts\n(need at least 5 minutes balance)
    accepted_by_provider --> cancelled: cancel

    in_progress --> completed: user ends
    in_progress --> completed: provider ends
    in_progress --> completed: system ends\n(not enough balance)

    completed --> [*]
    cancelled --> [*]
```

Example of a bad call: trying to end a session that never started → HTTP 400.

## Tables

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
        string role "USER or PROVIDER"
    }

    Wallet {
        int id PK
        int user_id FK
        decimal balance "never below 0"
    }

    RechargeTransaction {
        int id PK
        int user_id FK
        decimal amount
        string reference UK
        string status "pending success failed"
        datetime created_at
        datetime completed_at
    }

    WalletLedger {
        int id PK
        int wallet_id FK
        decimal amount "plus credit minus debit"
        string type "RECHARGE or SESSION_CHARGE"
        string reference
        decimal balance_after
        datetime created_at
    }

    ConsultationSession {
        int id PK
        int user_id FK
        int provider_id FK "can be null"
        string status
        decimal rate_per_minute "fixed once started"
        datetime started_at
        datetime ended_at
        int billed_minutes
        decimal total_billed
        string ended_by "user provider system"
        string end_reason
        datetime created_at
    }
```

Important DB rules:

1. Wallet balance cannot go below 0.
2. Ledger has a unique pair `(type, reference)` so the same recharge or the same
   session-minute is not applied twice.
3. A user can have only one session with status `in_progress` at a time.

## Design decisions (simple version)

### Put logic in services, not views
Views should only take the request, call a function, and return the response.
The real rules live in `wallet/services.py` and `consultations/services.py`.
That makes testing easier because you can call the functions directly.

### Lock the wallet row while updating
When money moves, use `select_for_update()` inside a transaction. That way two
requests cannot update the same wallet at the same time and leave a wrong balance.

### Do not charge / credit twice
- Recharge: each payment has a unique `reference`. If the success callback comes
  again, credit only once (status already `success`).
- Billing: each minute uses a reference like `"sessionId:minuteNumber"`. Same
  minute billed twice should not deduct twice.

### How billing works
Only **completed** minutes count. Example: rate = ₹50, session ran 3 full minutes
→ charge ₹150. Partial current minute is not billed until it completes.
Session fields `billed_minutes` and `total_billed` track what was already charged.

Code: `consultations.services.bill_session` and `POST /api/sessions/{id}/bill/`.
If the next minute cannot be paid, the session is completed with
`ended_by=system` and `end_reason=insufficient_balance`.

### Freeze the rate when the session starts
Copy `SESSION_RATE_PER_MINUTE` (₹50) onto the session. Later changes to the
setting must not change an ongoing or finished session.

### Pass `now` into billing helpers in tests
Functions that need the current time take an optional `now` argument. In tests
you pass a fixed time so you do not need to wait real minutes.
