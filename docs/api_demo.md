# API demo — full happy path

Data is stored in local **SQLite** (`db.sqlite3`) unless you switch settings to Postgres.

## Setup (3 commands after clone)

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
```

Optional demo users + tokens:

```bash
python manage.py seed_demo
python manage.py runserver
```

---

## PowerShell notes

On Windows PowerShell use `Invoke-RestMethod` (shown below).  
On macOS/Linux, equivalent `curl` examples are at the bottom.

---

## Happy path (PowerShell)

### 0) Seed tokens (or register manually)

```powershell
python manage.py seed_demo
```

Copy the printed USER token, PROVIDER token, and PROVIDER id into variables:

```powershell
$USER_TOKEN = "paste-user-token"
$PROVIDER_TOKEN = "paste-provider-token"
$PROVIDER_ID = 2   # use the printed PROVIDER id
```

Or register/login yourself:

```powershell
$alice = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/auth/register/" -ContentType "application/json" -Body '{"username":"alice2","password":"secret123","role":"USER"}'
$USER_TOKEN = $alice.token

$doc = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/auth/register/" -ContentType "application/json" -Body '{"username":"doc2","password":"secret123","role":"PROVIDER"}'
$PROVIDER_TOKEN = $doc.token
$PROVIDER_ID = $doc.user.id
```

### 1) Recharge wallet

```powershell
$recharge = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/wallet/recharge/" `
  -Headers @{ Authorization = "Token $USER_TOKEN" } `
  -ContentType "application/json" `
  -Body '{"amount":"500.00"}'
$REFERENCE = $recharge.reference
```

### 2) Mock payment callback

```powershell
$body = @{ reference = $REFERENCE; status = "success" } | ConvertTo-Json
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/wallet/recharge/callback/" `
  -Headers @{ "X-Webhook-Secret" = "dev-webhook-secret" } `
  -ContentType "application/json" `
  -Body $body
```

Check balance (expect 500.00):

```powershell
Invoke-RestMethod -Method Get -Uri "http://127.0.0.1:8000/api/wallet/" -Headers @{ Authorization = "Token $USER_TOKEN" }
```

### 3) Create → assign → accept → start

```powershell
$session = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/sessions/" `
  -Headers @{ Authorization = "Token $USER_TOKEN" } `
  -ContentType "application/json" -Body '{}'
$SESSION_ID = $session.id

$assignBody = @{ provider_id = $PROVIDER_ID } | ConvertTo-Json
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/sessions/$SESSION_ID/assign/" `
  -Headers @{ Authorization = "Token $USER_TOKEN" } `
  -ContentType "application/json" -Body $assignBody

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/sessions/$SESSION_ID/accept/" `
  -Headers @{ Authorization = "Token $PROVIDER_TOKEN" } `
  -ContentType "application/json" -Body '{}'

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/sessions/$SESSION_ID/start/" `
  -Headers @{ Authorization = "Token $USER_TOKEN" } `
  -ContentType "application/json" -Body '{}'
```

### 4) Bill (after real time passes, or use tests for fake clock)

Billing charges **completed** minutes only. In a live demo, wait 1–2 minutes, then:

```powershell
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/sessions/$SESSION_ID/bill/" `
  -Headers @{ Authorization = "Token $USER_TOKEN" } `
  -ContentType "application/json" -Body '{}'
```

For exact 2-minute billing without waiting, use the automated test:

```bash
python manage.py test consultations.tests.test_billing.BillingServiceTests.test_happy_path_bills_two_minutes_then_end
```

### 5) End session

```powershell
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/sessions/$SESSION_ID/end/" `
  -Headers @{ Authorization = "Token $USER_TOKEN" } `
  -ContentType "application/json" -Body '{}'
```

---

## curl examples (macOS / Linux / curl.exe)

```bash
# register user
curl -X POST http://127.0.0.1:8000/api/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"username":"alice2","password":"secret123","role":"USER"}'

# recharge
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/ \
  -H "Authorization: Token USER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"amount":"500.00"}'

# callback
curl -X POST http://127.0.0.1:8000/api/wallet/recharge/callback/ \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -H "Content-Type: application/json" \
  -d '{"reference":"REFERENCE","status":"success"}'

# create session
curl -X POST http://127.0.0.1:8000/api/sessions/ \
  -H "Authorization: Token USER_TOKEN"

# assign
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/assign/ \
  -H "Authorization: Token USER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"provider_id":PROVIDER_ID}'

# accept
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/accept/ \
  -H "Authorization: Token PROVIDER_TOKEN"

# start
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/start/ \
  -H "Authorization: Token USER_TOKEN"

# bill
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/bill/ \
  -H "Authorization: Token USER_TOKEN"

# end
curl -X POST http://127.0.0.1:8000/api/sessions/SESSION_ID/end/ \
  -H "Authorization: Token USER_TOKEN"
```

On Windows PowerShell, prefer `curl.exe` or the `Invoke-RestMethod` block above (`curl` alone is an alias for `Invoke-WebRequest`).
