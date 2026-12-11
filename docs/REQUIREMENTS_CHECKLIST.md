# Assignment requirements → code / tests

| Requirement | Where it is satisfied |
|-------------|------------------------|
| Prepaid wallet with balance | `wallet/models.py` `Wallet`; `GET /api/wallet/` |
| Balance never negative | CheckConstraint + `debit_wallet` raises `InsufficientBalance`; test `wallet.tests.WalletServiceTests.test_debit_wallet_never_goes_negative` |
| View balance | `wallet/views.py` `WalletBalanceView`; test `test_balance_view` |
| Mock recharge initiate | `initiate_recharge`; `POST /api/wallet/recharge/` |
| Mock recharge callback pending/success/failed | `complete_recharge_callback`; `POST /api/wallet/recharge/callback/` |
| Duplicate successful callback credits once | Service + ledger unique; tests `test_duplicate_callback_credits_only_once`, `test_callback_success_and_duplicate` |
| Session state machine | `consultations/services.py` `TRANSITIONS` |
| Assign / accept / start / end | `/api/sessions/{id}/assign\|accept\|start\|end/` |
| Cancel path | `/api/sessions/{id}/cancel/` |
| Invalid transition → HTTP 400 | `InvalidStateTransition`; test `test_invalid_transition_end_before_start_returns_400` |
| One in_progress session per user | Partial UniqueConstraint + start check; test `test_second_in_progress_session_rejected` |
| Rate fixed once started | Copied/frozen on session; test `test_rate_frozen_after_start_even_if_settings_change` |
| Min balance to start = 5 × rate | `start_session`; test `test_insufficient_balance_blocks_start` |
| Per-minute billing | `bill_session`; `POST /api/sessions/{id}/bill/` |
| Track billed minutes / total | `ConsultationSession.billed_minutes`, `total_billed` |
| Same minute not charged twice | Ledger ref `{session_id}:{minute}`; test `test_duplicate_billing_same_minute_charges_once` |
| Insufficient mid-session → system end | `_system_end_insufficient`; test `test_balance_runs_out_system_ends` |
| ended_by / end_reason persisted | model fields; system uses `insufficient_balance` |
| USER vs PROVIDER roles | `accounts.User.role`; `IsUser` / `IsProvider` |
| Token auth | DRF `TokenAuthentication` |
| Happy path recharge → session → bill 2 min → end | `test_happy_path_bills_two_minutes_then_end` |
| README setup/run/test | `README.md` |
| State / ER diagrams | `docs/ARCHITECTURE.md` (+ short diagram in README) |
| Design decisions | README + `docs/ARCHITECTURE.md` |
| AI disclosure | README “AI tools disclosure” |
| Demo seed | `python manage.py seed_demo` |
| API demo script | `docs/api_demo.md` |

## Test commands

```bash
python manage.py test
python manage.py check
```
