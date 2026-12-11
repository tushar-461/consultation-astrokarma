# Wallet walkthrough (study notes)

Read this with the project open. For each section, open the file, find the
same lines, and check that your understanding matches the code.

---

## 0. First: how to run the project

You do **not** need Postgres or Postman for local work.

### Database: SQLite (local file), not Postgres

In `config/settings.py`:

```python
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}
```

That means:

- Data is stored in a file: `db.sqlite3` in the project root
- Django creates/updates that file when you run `migrate`
- You do **not** need to install PostgreSQL for this assignment locally
- The models/constraints are written so they can also work on Postgres later

### Commands (Windows PowerShell)

```powershell
cd C:\Users\RAJESH\Desktop\wallet-based-billing

# activate virtual environment
.\.venv\Scripts\Activate.ps1

# install packages (first time only, or after requirements change)
pip install -r requirements.txt

# create / update tables in db.sqlite3
python manage.py migrate

# start the backend server
python manage.py runserver
```

Server URL: `http://127.0.0.1:8000/`

Stop the server with `Ctrl + C`.

### Run automated tests (no Postman needed)

```powershell
python manage.py test wallet
# or everything:
python manage.py test
```

### How to call APIs without Postman

Use **curl** in PowerShell, or the browser extension you like later.
Examples below use curl.

---

## 1. How many APIs exist right now?

**5 working APIs** (consultations are not built yet).

| # | Method | Full URL | Auth | Status |
|---|--------|----------|------|--------|
| 1 | `POST` | `/api/auth/register/` | none | working |
| 2 | `POST` | `/api/auth/login/` | none | working |
| 3 | `GET` | `/api/wallet/` | Token + role USER | working |
| 4 | `POST` | `/api/wallet/recharge/` | Token + role USER | working |
| 5 | `POST` | `/api/wallet/recharge/callback/` | header `X-Webhook-Secret` | working |
| — | — | `/api/consultations/*` | — | **not built yet** (empty urls) |

Root wiring is in `config/urls.py`:

```python
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.urls")),
    path("api/wallet/", include("wallet.urls")),
    path("api/consultations/", include("consultations.urls")),
]
```

---

## 2. `accounts/models.py` — custom User

Open: `accounts/models.py`

```python
class User(AbstractUser):
    class Role(models.TextChoices):
        USER = "USER", "User"
        PROVIDER = "PROVIDER", "Provider"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.USER,
    )
```

### What each part means

| Piece | Meaning |
|-------|---------|
| `AbstractUser` | Django already gives username, password, email, etc. We reuse that. |
| `Role` | Allowed values only: `USER` or `PROVIDER` |
| `role` field | Stored in DB as a short string. Default is `USER`. |

### Why this design?

- Assignment needs two kinds of people: customer vs provider
- Putting `role` on User is simpler than separate tables for this size of project
- Wallet APIs use `IsUser` so a PROVIDER cannot open `/api/wallet/`

Also check settings:

```python
AUTH_USER_MODEL = "accounts.User"
```

This must be set before the first migration. Otherwise Django would use the
default user table and changing later is painful.

---

## 3. `wallet/models.py` — three tables

Open: `wallet/models.py`

### 3.1 `Wallet`

```python
class Wallet(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wallet",
    )
    balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(balance__gte=0),
                name="wallet_balance_non_negative",
            ),
        ]
```

| Field / rule | Why |
|--------------|-----|
| `user` **OneToOne** | One person → one wallet. Not ForeignKey, because ForeignKey would allow many wallets per user. |
| `on_delete=CASCADE` | If user is deleted, wallet goes too. |
| `related_name="wallet"` | Lets you write `user.wallet` |
| `balance` Decimal(12,2) | Money needs exact cents. Avoid float. |
| CheckConstraint `balance >= 0` | Even if Python bugs, DB refuses a negative balance. |

**What the constraint protects against:** a bug that saves `balance = -10`.

---

### 3.2 `RechargeTransaction`

```python
class RechargeTransaction(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recharge_transactions",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=64, unique=True)
    status = models.CharField(...)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
```

| Field / rule | Why |
|--------------|-----|
| `user` **ForeignKey** | One user can recharge many times. |
| `amount` | How much they asked to add. |
| `reference` **unique** | Payment id. Same id must not create two different recharge rows. |
| `status` | Lifecycle: pending → success or failed. |
| `created_at` | When recharge was started. |
| `completed_at` | When callback finished it (null while pending). |

**Why ForeignKey (not OneToOne)?** A user tops up many times over their life.

**What `unique=True` on reference protects against:** two rows with the same payment id.

---

### 3.3 `WalletLedger`

```python
class WalletLedger(models.Model):
    wallet = models.ForeignKey(Wallet, on_delete=models.CASCADE, ...)
    amount = models.DecimalField(...)   # +credit / -debit
    type = models.CharField(...)        # RECHARGE or SESSION_CHARGE
    reference = models.CharField(...)
    balance_after = models.DecimalField(...)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["type", "reference"],
                name="wallet_ledger_unique_type_reference",
            ),
        ]
```

| Field / rule | Why |
|--------------|-----|
| `wallet` ForeignKey | One wallet has many history rows. |
| `amount` signed | `+100` means money in; `-50` means money out. |
| `type` | Why the money moved. |
| `reference` | Link to recharge id, or later `"sessionId:minute"`. |
| `balance_after` | Snapshot after this row (useful for debugging). |
| Unique `(type, reference)` | Same recharge / same minute cannot write two ledger rows. |

**What this constraint protects against:** double credit or double charge for the same event.

---

## 4. `wallet/services.py` — money rules

Open: `wallet/services.py`

Views call these functions. Do not put money logic in views.

### 4.1 `get_or_create_wallet`

```python
def get_or_create_wallet(user) -> Wallet:
    wallet, _ = Wallet.objects.get_or_create(user=user)
    return wallet
```

- If wallet exists → return it
- If not → create with balance `0.00`
- Used by balance API and before recharge

---

### 4.2 `initiate_recharge`

```python
@transaction.atomic
def initiate_recharge(user, amount: Decimal) -> RechargeTransaction:
    amount = Decimal(amount)
    if amount <= 0:
        raise InvalidRecharge("Recharge amount must be greater than zero.")

    get_or_create_wallet(user)
    reference = uuid.uuid4().hex
    return RechargeTransaction.objects.create(
        user=user,
        amount=amount,
        reference=reference,
        status=RechargeTransaction.Status.PENDING,
    )
```

Line by line:

1. `@transaction.atomic` — if something fails mid-way, DB changes roll back
2. Convert amount to `Decimal`
3. Reject `0` or negative
4. Make sure wallet exists (still balance 0 — money is **not** added yet)
5. Make a random unique `reference`
6. Save a **pending** recharge row

Money is added only later in the callback.

---

### 4.3 `complete_recharge_callback` (idempotent)

Important lines:

```python
@transaction.atomic
def complete_recharge_callback(reference: str, status: str) -> RechargeTransaction:
    txn = (
        RechargeTransaction.objects.select_for_update()
        .get(reference=reference)
    )
    # ...
    if txn.status == RechargeTransaction.Status.SUCCESS:
        if status == RechargeTransaction.Status.SUCCESS:
            return txn   # already done → do NOT credit again
        raise InvalidRecharge(...)
    # ...
    wallet = Wallet.objects.select_for_update().get(user=txn.user)
    wallet.balance = wallet.balance + txn.amount
    wallet.save(update_fields=["balance"])
    WalletLedger.objects.create(...)
    txn.status = RechargeTransaction.Status.SUCCESS
    txn.save(...)
```

#### Why `transaction.atomic`?

All of these must succeed together:

- update wallet balance
- create ledger row
- mark recharge success

If ledger insert fails after balance update, without atomic you could have
money added with no history. With atomic, everything rolls back.

#### Why `select_for_update`?

It locks the row until the transaction ends.

Tiny bad example without locking:

1. Two callbacks for the same pending recharge arrive at the same time
2. Both read `status=pending`
3. Both add ₹100
4. Wallet becomes ₹200 instead of ₹100

With `select_for_update`, the second request waits, then sees `status=success`
and returns without adding money again.

#### Status paths (memorize this)

| Current status | Incoming status | Result |
|----------------|-----------------|--------|
| pending | success | credit once, mark success |
| pending | failed | mark failed, no credit |
| success | success | return same row, no second credit |
| success | failed | 400 error |
| failed | failed | return same row |
| failed | success | 400 error |

---

### 4.4 `debit_wallet`

```python
@transaction.atomic
def debit_wallet(wallet, amount, reference, type) -> WalletLedger:
    amount = Decimal(amount)
    if amount <= 0:
        raise InvalidRecharge("Debit amount must be greater than zero.")

    locked = Wallet.objects.select_for_update().get(pk=wallet.pk)
    if locked.balance < amount:
        raise InsufficientBalance(...)

    locked.balance = locked.balance - amount
    locked.save(update_fields=["balance"])

    return WalletLedger.objects.create(
        wallet=locked,
        amount=-amount,          # negative = money out
        type=type,
        reference=reference,
        balance_after=locked.balance,
    )
```

- Used later by session billing
- If balance is too low → raise error, leave balance unchanged
- DB CheckConstraint is a second safety net against negative balance

Tiny bad example without check:

- Balance ₹30, charge ₹50 → balance becomes -20 (assignment fails this case)

---

## 5. `wallet/urls.py` — route names

Open: `wallet/urls.py`

```python
urlpatterns = [
    path("", WalletBalanceView.as_view(), name="wallet-balance"),
    path("recharge/", InitiateRechargeView.as_view(), name="wallet-recharge"),
    path(
        "recharge/callback/",
        RechargeCallbackView.as_view(),
        name="wallet-recharge-callback",
    ),
]
```

Because root mounts this at `api/wallet/`, full paths become:

- `/api/wallet/`
- `/api/wallet/recharge/`
- `/api/wallet/recharge/callback/`

---

## 6. `wallet/views.py` — thin HTTP layer

Open: `wallet/views.py`

Pattern for every view:

1. Check permission
2. Validate body with serializer
3. Call service
4. Convert exceptions to JSON status codes
5. Return response

### API A — Get balance

**Flow**

`GET /api/wallet/`  
→ `WalletBalanceView.get`  
→ `services.get_or_create_wallet`  
→ `Wallet` table  
→ `WalletBalanceSerializer`

```python
class WalletBalanceView(APIView):
    permission_classes = [IsUser]

    def get(self, request):
        wallet = services.get_or_create_wallet(request.user)
        return Response(WalletBalanceSerializer(wallet).data)
```

**Sample request**

```http
GET /api/wallet/
Authorization: Token <your-token>
```

**Sample response `200`**

```json
{ "balance": "0.00" }
```

---

### API B — Start recharge

**Flow**

`POST /api/wallet/recharge/`  
→ `InitiateRechargeView.post`  
→ `InitiateRechargeSerializer` (amount > 0)  
→ `services.initiate_recharge`  
→ insert `RechargeTransaction(pending)`  
→ `RechargeTransactionSerializer`

```python
serializer = InitiateRechargeSerializer(data=request.data)
serializer.is_valid(raise_exception=True)
txn = services.initiate_recharge(request.user, serializer.validated_data["amount"])
return Response(RechargeTransactionSerializer(txn).data, status=201)
```

**Sample request**

```http
POST /api/wallet/recharge/
Authorization: Token <your-token>
Content-Type: application/json

{ "amount": "500.00" }
```

**Sample response `201`**

```json
{
  "reference": "a1b2c3d4...",
  "amount": "500.00",
  "status": "pending",
  "created_at": "2026-12-12T...",
  "completed_at": null
}
```

---

### API C — Recharge callback (mock webhook)

**Flow**

`POST /api/wallet/recharge/callback/`  
→ `HasWebhookSecret` checks header  
→ `RechargeCallbackSerializer`  
→ `services.complete_recharge_callback`  
→ maybe update `Wallet` + insert `WalletLedger` + update txn  
→ JSON response

```python
permission_classes = [HasWebhookSecret]
authentication_classes = []  # no user token
```

Secret is in settings:

```python
WEBHOOK_SECRET = "dev-webhook-secret"
```

Header required:

```http
X-Webhook-Secret: dev-webhook-secret
```

**Sample request**

```http
POST /api/wallet/recharge/callback/
X-Webhook-Secret: dev-webhook-secret
Content-Type: application/json

{ "reference": "a1b2c3d4...", "status": "success" }
```

**Sample response `200` (first time)**

```json
{
  "reference": "a1b2c3d4...",
  "amount": "500.00",
  "status": "success",
  "created_at": "...",
  "completed_at": "..."
}
```

Call the **same body again** → still `200`, wallet balance does **not** increase twice.

Unknown reference → `404`  
Conflict (failed then success) → `400`  
Wrong secret → `403`

---

## 7. `wallet/tests.py` — what each test proves

Open: `wallet/tests.py`

Two groups:

### Service tests (`WalletServiceTests`)

| Test | Proves |
|------|--------|
| `test_get_or_create_wallet` | Wallet created once |
| `test_initiate_recharge_rejects_non_positive_amount` | 0 / negative rejected |
| `test_successful_callback_credits_once` | Success adds money + 1 ledger row |
| `test_duplicate_callback_credits_only_once` | Second success does not double credit |
| `test_failed_callback_does_not_credit` | Failed leaves balance 0 |
| `test_failed_then_success_is_rejected` | Conflict raises `InvalidRecharge` |
| `test_debit_wallet_never_goes_negative` | Debit too large raises, balance unchanged |
| `test_debit_wallet_success` | Normal debit works, ledger amount is negative |

### API tests (`WalletAPITests`)

| Test | Proves |
|------|--------|
| `test_balance_view` | GET balance works with token |
| `test_balance_view_rejects_provider` | PROVIDER gets 403 |
| `test_recharge_initiation` | POST recharge returns pending + reference |
| `test_invalid_amount_rejected` | amount 0 → 400 |
| `test_callback_success_and_duplicate` | webhook success twice → credit once |
| `test_callback_unknown_reference_404` | bad reference → 404 |
| `test_callback_rejects_bad_secret` | wrong secret → 403 |

Key duplicate assertion to remember:

```python
self.assertEqual(wallet.balance, Decimal("100.00"))
self.assertEqual(
    WalletLedger.objects.filter(reference=reference).count(),
    1,
)
```

---

## 8. Manual test plan (curl, no Postman)

Start server first:

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py runserver
```

Keep that terminal open. Open a **second** PowerShell for requests.

### Step 1 — Register a USER

```powershell
curl -X POST http://127.0.0.1:8000/api/auth/register/ `
  -H "Content-Type: application/json" `
  -d "{\"username\":\"alice\",\"password\":\"secret123\",\"email\":\"a@x.com\",\"role\":\"USER\"}"
```

Copy `token` from the JSON response. Example:

```json
{ "token": "abc123...", "user": { "id": 1, "username": "alice", "role": "USER" } }
```

### Step 2 — Check balance (should be 0)

Replace `TOKEN` with your token:

```powershell
curl http://127.0.0.1:8000/api/wallet/ `
  -H "Authorization: Token TOKEN"
```

Expect: `{ "balance": "0.00" }`

### Step 3 — Start recharge

```powershell
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/ `
  -H "Authorization: Token TOKEN" `
  -H "Content-Type: application/json" `
  -d "{\"amount\":\"500.00\"}"
```

Copy `reference`. Status should be `pending`. Balance is still `0.00` until callback.

### Step 4 — Successful callback (add money)

```powershell
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/callback/ `
  -H "X-Webhook-Secret: dev-webhook-secret" `
  -H "Content-Type: application/json" `
  -d "{\"reference\":\"REFERENCE\",\"status\":\"success\"}"
```

Then GET balance again → expect `"500.00"`.

### Step 5 — Duplicate callback (must not double credit)

Run the **same** callback request again.

Expect:

- HTTP 200
- status still `success`
- GET balance still `"500.00"` (not 1000)

### Step 6 — Failed recharge does not credit

Start another recharge for `100.00`, then:

```powershell
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/callback/ `
  -H "X-Webhook-Secret: dev-webhook-secret" `
  -H "Content-Type: application/json" `
  -d "{\"reference\":\"NEW_REFERENCE\",\"status\":\"failed\"}"
```

Balance should stay `500.00` (no +100).

### Step 7 — Negative balance protection (via tests)

There is no public “debit” API yet (billing comes with consultations).
To verify debit protection today:

```powershell
python manage.py test wallet.tests.WalletServiceTests.test_debit_wallet_never_goes_negative
```

That test sets balance to 30, tries to debit 50, expects `InsufficientBalance`,
and checks balance stayed 30.

### Step 8 — Invalid amount

```powershell
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/ `
  -H "Authorization: Token TOKEN" `
  -H "Content-Type: application/json" `
  -d "{\"amount\":\"0\"}"
```

Expect HTTP 400.

---

## 9. Quick “interview” answers

**Where is data stored?**  
Local SQLite file `db.sqlite3`. Not Postgres unless you change settings later.

**Why services instead of putting logic in views?**  
Views handle HTTP. Services handle money rules. Easier to test and explain.

**Why token for wallet, but secret header for callback?**  
Wallet APIs are for the logged-in user. Callback pretends to be a payment
gateway webhook, so it uses a shared secret.

**What is built vs not built?**  
Auth + wallet are built (5 APIs). Consultation/session billing APIs are next.

---

## 10. Files checklist (open these while studying)

1. `accounts/models.py`
2. `wallet/models.py`
3. `wallet/exceptions.py`
4. `wallet/services.py`
5. `wallet/serializers.py`
6. `wallet/permissions.py`
7. `wallet/views.py`
8. `wallet/urls.py`
9. `wallet/tests.py`
10. `config/settings.py` (`DATABASES`, `WEBHOOK_SECRET`)
11. `config/urls.py`
