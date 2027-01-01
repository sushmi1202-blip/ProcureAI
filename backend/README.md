# ProcureAI Backend

Stage 12 verifies the complete backend. See [the verification report](STAGE12_REPORT.md) for results, limitations and commands. Orders remain internal demo records and are never sent to suppliers.

For a fresh installation, follow the [developer setup guide](../docs/DEVELOPER_SETUP.md). The [API reference](../docs/API.md) lists every route, its request fields and permissions. The interactive schemas are at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) while the server runs.

## Architecture

FastAPI routes receive requests and use Pydantic schemas to validate input and shape responses. Security dependencies check sessions, CSRF tokens and workspace membership. Services apply procurement rules and use SQLAlchemy to read and write SQLite. Alembic tracks changes to the database structure.

| Folder | Responsibility |
|---|---|
| `app/routers/` | HTTP methods and URLs |
| `app/schemas/` | Request validation and response fields |
| `app/services/` | Business rules, calculations and database operations |
| `app/models/` | Tables, relationships and constraints |
| `migrations/` | Versioned database changes |
| `tests/` | Tests using temporary databases |
| `scripts/` | Fictional data setup and read-only verification |

The sections below explain the tables, roles, workflows, comparison formula, risk rules, dashboard and settings in more detail. Run tests from `backend` with `.\.venv\Scripts\python.exe -m pytest -q -W error`.

## What is where?

- `app/main.py` starts FastAPI and registers the health route.
- `app/config.py` holds settings and local defaults.
- `app/database.py` creates the database engine and provides database sessions.
- `app/routers/health.py` implements the health check.
- `app/models/` describes the tables, their fields and links to other tables.
- `app/schemas/auth.py` describes login requests and safe responses.
- `app/services/auth_service.py` hashes passwords, manages sessions and limits login attempts.
- `app/security.py` checks sessions, CSRF tokens and workspace permissions.
- `app/routers/auth.py` contains the authentication URLs.
- `app/routers/suppliers.py` contains the supplier URLs.
- `app/schemas/supplier.py` validates supplier inputs and responses.
- `app/services/supplier_service.py` searches, saves and updates suppliers.
- `app/services/bom_parser.py` safely reads and validates CSV and Excel files.
- `app/services/bom_service.py` stores previews and imports confirmed BOMs.
- `app/routers/boms.py` contains the BOM endpoints.
- `app/upload_limits.py` limits incoming upload requests.
- `scripts/seed_demo_accounts.py` creates fictional local accounts.
- `scripts/seed_demo_data.py` creates fictional suppliers, BOMs, quotations, orders and risk assessments.
- `migrations/` contains Alembic's instructions for creating and changing tables.
- `alembic.ini` tells Alembic where to find those instructions.
- `data/` holds the local SQLite database.
- `tests/` contains automated tests.

## Run on Windows

Open PowerShell in the project root, then enter the backend folder.

```powershell
cd backend
```

Create the virtual environment if it does not already exist. It keeps this project's Python packages separate from other projects.

```powershell
python -m venv .venv
```

Install the packages and start the server.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Using the Python executable directly avoids needing to change PowerShell's script execution settings.

Open these addresses in your browser while the server is running.

- Health check — http://127.0.0.1:8000/health
- Interactive API documentation — http://127.0.0.1:8000/docs

The health check should return `{"status":"ok","database":"connected"}`. It runs a small query to confirm SQLite is reachable. The database file is at `data/procureai.db`. Alembic creates the tables when you run the upgrade command.

Press Ctrl+C in the terminal to stop the server.

## Run the test

From the `backend` folder, run

```powershell
.\.venv\Scripts\python.exe -m pytest
```

The tests use separate temporary databases. They check the health endpoint, model relationships, constraints and migration upgrades and downgrades.

## Database migrations

An Alembic migration is a saved set of instructions for changing the database structure. Run these commands from the `backend` folder.

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
```

The first command shows the current migration. The second applies outstanding migrations. The third checks whether the models have changes that need a new migration.

When models change in a future stage, generate a migration with `alembic revision --autogenerate -m "Describe the change"` using the same Python executable. Review the generated file before applying it. Back up the database before changing a database with important data. Downgrades can delete data.

## Database layout

- Users belong to workspaces through memberships. Session rows store hashed session identifiers and expiration times.
- Suppliers and BOMs belong to a workspace. BOM items belong to a BOM.
- Quotations link a supplier and optionally a BOM in the same workspace. Quotation items can link to that BOM's items.
- A purchase order links to one quotation and its supplier. Order items hold a snapshot of agreed quantities and prices.
- Risk assessments belong to suppliers. Notifications and audit events belong to workspaces.

SQLite foreign keys are enabled on each application connection. Prices use integer minor units, such as cents for USD. Dates and timestamps are intended to be UTC where applicable. SQLite does not preserve timezone information in its datetime columns.

The database checks basic values and relationships. Authentication provides workspace access checks. Quotation totals and status transitions are handled by the quotation service.

## Seed fictional procurement data

From the `backend` folder, run

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.seed_demo_data
```

The script creates the `ProcureAI Demo` workspace, five suppliers, two BOMs with five items, five quotations with five items, three purchase orders with three items, and five sample risk assessments. Prices are in USD cents. The risk assessments are fictional, prewritten examples.

You can run the command again. It adds missing demo records, keeps existing values and stops if it finds conflicting relationships. The changes run in one transaction, so a conflict rolls back that run. The script is disabled in production.

BOMs and orders need a creator or approver. If the demo admin already belongs to the workspace, the script uses that account. Otherwise it creates a disabled `seed@procureai.example` identity with a randomly generated, discarded password and stores only its hash. This identity cannot log in.

To create usable demo login accounts, run the separate command below. It works before or after the procurement seed and prompts you to choose a password.

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_demo_accounts
```

No supplier information is fetched or sent externally. These records are local examples for development.

## Try authentication locally

From the `backend` folder, apply migrations and create demo accounts.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.seed_demo_accounts
```

The script asks you to choose and confirm a password of 12–128 characters. It stores only Argon2 hashes. The fictional emails are `admin@procureai.example`, `buyer@procureai.example` and `viewer@procureai.example`. Running the script again leaves existing accounts unchanged.

Start the server with

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Use the [API documentation](http://127.0.0.1:8000/docs) or a separate HTTP client to explore the routes. The login request uses JSON with `email` and `password`. Send an `Origin` header matching a configured trusted origin. The response sets an HttpOnly session cookie and returns a CSRF token. Keep the token private and send it in the `X-CSRF-Token` header for logout and other authenticated changes. The client must also send the session cookie.

| Method | URL | Purpose |
|---|---|---|
| POST | `/api/v1/auth/login` | Start a session |
| GET | `/api/v1/auth/me` | Show the current user and memberships |
| GET | `/api/v1/auth/csrf` | Retrieve the session's CSRF token |
| POST | `/api/v1/auth/logout` | End the session |
| GET | `/api/v1/auth/workspaces/{id}/access` | Check access to a workspace |

Here is a PowerShell example. The credential dialog keeps the password out of your command history.

```powershell
$credentials = Get-Credential -UserName "admin@procureai.example" -Message "Enter your demo password"
$origin = @{ Origin = "http://127.0.0.1:5173" }
$body = @{
    email = $credentials.UserName
    password = $credentials.GetNetworkCredential().Password
} | ConvertTo-Json
$login = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/auth/login" -Method Post -Headers $origin -ContentType "application/json" -Body $body -SessionVariable session
Remove-Variable body, credentials
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/auth/me" -WebSession $session
$logoutHeaders = @{ Origin = $origin.Origin; "X-CSRF-Token" = $login.csrf_token }
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/auth/logout" -Method Post -Headers $logoutHeaders -WebSession $session
Remove-Variable login, session, logoutHeaders
```

## Permissions and security

- Admin can read and manage suppliers, manage the workspace, write procurement records and approve orders.
- Buyer can read suppliers and read and write procurement records.
- Viewer can read suppliers and workspace procurement information.

These permissions are available as reusable checks in `app/security.py`. Access to a different workspace is denied even for an admin.

Sessions expire after 60 minutes by default. Only a hash of the random session ID is stored in SQLite. Logout deletes the session. Cookies use HttpOnly and SameSite=Lax. In development, Secure is off to support local HTTP. In production, set `ENVIRONMENT=production` and configure explicit HTTPS origins in both `FRONTEND_ORIGINS` and `AUTH_TRUSTED_ORIGINS`. Production cookies use Secure and the `__Host-` prefix. Serve the application over HTTPS.

Login attempts are counted in SQLite across workers. By default, the limits are 5 attempts per email in 5 minutes and 30 per client IP in 1 minute. A successful login clears the email counter. Configure trusted proxy handling carefully when deploying so the server sees the correct client IP.

The frontend remains unconnected. Quotation and purchase-order routes are available through the backend API.

## Supplier API

Every supplier request requires a signed-in session and a `workspace_id` query parameter. Use the workspace ID returned by `GET /api/v1/auth/me`. Only members of that workspace can access its suppliers.

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/v1/suppliers?workspace_id=1` | List suppliers |
| POST | `/api/v1/suppliers?workspace_id=1` | Create a supplier |
| GET | `/api/v1/suppliers/1?workspace_id=1` | View one supplier |
| PATCH | `/api/v1/suppliers/1?workspace_id=1` | Update or deactivate a supplier |

Replace the example IDs with your own demo workspace and supplier IDs. Admins can create and update suppliers. Buyers and Viewers can view them. POST and PATCH also require the trusted `Origin` and `X-CSRF-Token` headers described above.

The list supports `q` for a name search, `category` for an exact category filter, and `status` for `active` or `inactive`. Use `limit` (1–100, default 20) and `offset` (default 0) to page through results. The response contains `items`, `total`, `limit` and `offset`.

An example create body follows.

```json
{
  "name": "Cobalt Demo Parts",
  "category": "Fasteners",
  "lead_days": 14,
  "score": 88,
  "status": "active"
}
```

Name and category are required. Lead days and score are optional. A PATCH body contains only the fields you want to change. To deactivate a supplier, send `{"status":"inactive"}`. The supplier and its historical quotations and orders remain in the database.

The API returns 401 for missing sessions, 403 for insufficient permissions or failed CSRF checks, 404 for inaccessible workspaces or missing suppliers, 409 for duplicate names, and 422 for invalid inputs.

## BOM CSV and Excel API

BOM means Bill of Materials. Admins and Buyers can preview and import files. Viewers can list and view imported BOMs. Every endpoint requires a login session and a `workspace_id` query parameter. POST requests also require the trusted `Origin` and `X-CSRF-Token` headers.

| Method | URL | Purpose |
|---|---|---|
| POST | `/api/v1/boms/preview?workspace_id=1` | Upload and validate a file |
| POST | `/api/v1/boms/import?workspace_id=1` | Save a valid preview |
| GET | `/api/v1/boms?workspace_id=1` | List BOMs with `limit` and `offset` |
| GET | `/api/v1/boms/1?workspace_id=1` | View a BOM and its materials |

### Prepare a file

Use UTF-8 CSV or an Excel `.xlsx` workbook. The first row contains column names. The required columns are `name` and `quantity`. The optional `unit` column defaults to `pcs`. Excel uses the first visible worksheet.

```csv
name,quantity,unit
Steel bracket,12,pcs
Hex fastener,2.5,kg
```

### Preview and import

1. Sign in using the authentication endpoints and keep the session cookie and CSRF token.
2. In the [API documentation](http://127.0.0.1:8000/docs), open **BOMs**, select the preview endpoint and choose the file in the `file` field. Supply the workspace ID and CSRF header.
3. Check `valid`, `rows` and `errors` in the response. Row numbers refer to the input file. Fix any errors and upload again.
4. For a valid preview, copy its `preview_token` into the import request with a name.

```json
{
  "name": "Demo Assembly",
  "preview_token": "paste-the-token-returned-by-preview"
}
```

The example token is a placeholder. Each real token expires after 15 minutes, belongs to the user and workspace that created it, and can be used once. A preview does not create a BOM until import succeeds. Original uploaded files are not retained.

### Upload safety

Files are limited to 5 MiB, 2,000 data rows and 32 columns. Quantities must be positive and have at most four decimal places. Excel archive size, compression, XML and relationships are checked. Macros, external links, embedded files and formulas in the imported worksheet are rejected. Formulas are never calculated. Invalid rows produce up to 100 errors.

If the file is too large, the API returns 413. Unsupported file types return 415. Invalid file structure returns 422. A file with invalid material rows returns a preview with `valid: false` and no import token.

## Quotation API

A quotation records a supplier's proposed prices. It belongs to one workspace and can optionally refer to a BOM. A line can also refer to an item in that BOM. The API checks these links before saving.

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/v1/quotations?workspace_id=1` | List quotations |
| POST | `/api/v1/quotations?workspace_id=1` | Create a draft |
| GET | `/api/v1/quotations/1?workspace_id=1` | View a quotation and its lines |
| PATCH | `/api/v1/quotations/1?workspace_id=1` | Edit a draft |
| POST | `/api/v1/quotations/1/status?workspace_id=1` | Change status |

Use your own demo IDs. All requests require a login session. Admins and Buyers can write quotations. Viewers can read them. Write requests also need the trusted `Origin` and `X-CSRF-Token` headers described in the authentication section. The list accepts `limit` (1–100, default 20) and `offset` (default 0).

### Create a fictional quotation

```json
{
  "reference": "QT-DEMO-01",
  "supplier_id": 1,
  "bom_id": null,
  "currency": "USD",
  "date": "2026-06-01",
  "valid_until": "2026-07-01",
  "items": [
    {"description": "Demo bracket", "quantity": "2.5", "unit": "pcs", "unit_price_minor": 199}
  ]
}
```

`unit_price_minor` is an integer in cents or paise. For USD, 199 means $1.99. Supported currencies are USD, EUR, GBP, INR, CAD and AUD, each with two decimal places. Send quantities as decimal strings or whole numbers. Each line is rounded to the nearest minor unit, with halves rounded up. The total is the sum of these rounded lines. The calculation uses integer arithmetic and does not accept client-supplied totals. Taxes and discounts are not included.

To link a line to a BOM, provide both the quotation's `bom_id` and the line's `bom_item_id`. The item must belong to that BOM. The supplier and BOM must belong to the same workspace. Inactive suppliers cannot be used for new quotations.

### Edit and change status

PATCH accepts `reference`, `date`, `valid_until`, `currency` and `items` while the quotation is a draft. Sending `items` replaces the entire line list. Changing currency requires new items with prices in that currency. Supplier and BOM links remain fixed after creation.

Send `{"status":"received"}` to the status endpoint, then `{"status":"under_review"}`. Finally send `{"status":"accepted"}` or `{"status":"rejected"}`. Both final statuses are permanent. Invalid transitions and edits to non-drafts return 409. Invalid input returns 422. Missing or inaccessible references return 404.

The code lives in `app/schemas/quotation.py` for input and output rules, `app/services/quotation_service.py` for calculations and workflow, and `app/routers/quotations.py` for the API routes. Existing database tables support this stage without a new migration.

## Purchase order API

A purchase order is an internal record created from an accepted quotation. The supplier, currency, quantities and prices are copied from that quotation. Each quotation can produce only one order, even if the order is later cancelled. No supplier messages or external orders are sent.

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/v1/purchase-orders?workspace_id=1` | List orders |
| POST | `/api/v1/purchase-orders?workspace_id=1` | Create a draft from an accepted quotation |
| GET | `/api/v1/purchase-orders/1?workspace_id=1` | View order details |
| PATCH | `/api/v1/purchase-orders/1?workspace_id=1` | Edit the date of a draft |
| POST | `/api/v1/purchase-orders/1/status?workspace_id=1` | Change status |

Replace the example IDs with your demo IDs. All requests require a session and workspace membership. Write requests also require `Origin` and `X-CSRF-Token`. The list accepts `limit` (1–100) and `offset` for pagination.

### Create an order

Send a body like this using the ID of an accepted demo quotation.

```json
{"quotation_id": 1, "date": "2026-06-26"}
```

The date is optional and defaults to the server's current date. The supplier is taken from the quotation. An optional `supplier_id` must match it. The server generates the reference and copies the line items. Prices and totals cannot be edited on the order. Totals use integer minor units and the same per-line half-up rounding as quotations.

### Status and permissions

The usual path is `draft` → `pending_approval` → `approved` → `ordered` → `partially_received` → `received`. An ordered record may go directly to `received`. Drafts and pending orders can be cancelled by Buyers or Admins. Cancelling an approved or ordered record requires an Admin. Received and cancelled records are final. A partially received record can only move to received.

Admins and Buyers can create orders, edit draft dates and advance the workflow. Only Admins can approve. Viewers can read. Send a status body such as `{"status":"pending_approval"}`. Invalid transitions return 409. Permission failures return 403.

Creation, date edits and status changes are recorded in the `audit_events` table with the workspace, user, order ID and action. The order and its audit entry are saved together. The `ordered` status is an internal record only.

The route, validation and workflow files are `app/routers/purchase_orders.py`, `app/schemas/purchase_order.py` and `app/services/purchase_order_service.py`. The Stage 8 migration expands the status constraint and maps old `in_transit` records to `ordered` and `delivered` records to `received`. It preserves existing order lines. Downgrading collapses newer statuses to their closest older equivalents, so back up the database first.

From the backend folder, run `.\.venv\Scripts\python.exe -m alembic upgrade head` in PowerShell. Run the API and open [interactive documentation](http://127.0.0.1:8000/docs) to explore **Purchase Orders**.

## Supplier comparison API

The comparison uses stored records only. It does not use AI, live market prices or supplier integrations. Admins, Buyers and Viewers can read comparisons in their own workspace.

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/v1/suppliers/comparison?workspace_id=1&quotation_id=1` | Compare suppliers against a reference quotation |
| GET | `/api/v1/suppliers/1/comparison?workspace_id=1&quotation_id=1` | View one supplier using the same comparison method |

Replace the IDs with your demo IDs. `quotation_id` is optional. Without it, prices are unavailable and the other available components are still shown. A reference quotation must belong to the workspace and contain at least one line.

### When prices are comparable

The reference defines the complete set of lines and currency. A candidate must have the same descriptions (ignoring case and repeated spaces), exact quantities, and units (case-sensitive). Repeated lines must also match. The currency must match exactly. There is no currency conversion. For each supplier, the newest matching quotation by quotation date, then ID, is used. Candidates must be received, under review or accepted. Dates and validity dates are returned so you can judge whether a stored quote is still relevant. Expiry is not automatically filtered.

If a price cannot be compared, `price` is null and `price_unavailable_reason` explains why. A missing value is never replaced with a guessed price.

### How the score works

| Component | Weight | Calculation |
|---|---:|---|
| Price | 40 | Lowest comparable total ÷ supplier total × 100 |
| Lead time | 25 | (Shortest lead days + 1) ÷ (supplier lead days + 1) × 100 |
| Performance | 25 | The stored supplier score, from 0 to 100 |
| Risk | 10 | Latest assessment: low = 100, medium = 60, high = 20 |

When the lowest price is zero, zero-price quotes receive 100 and other quotes receive 0. The overall score is the weighted average of available components. Missing values and unknown risk are excluded. `coverage_percent` shows how much of the original weight is available. A score with low coverage is less complete. If no components are available, the score is null. Scores are returned as decimal strings with two places.

The lowest price and shortest lead time are calculated across all suppliers in the workspace, including inactive suppliers. Filters affect the displayed results only. Both endpoints use the same baseline. Risk uses the latest recorded assessment by assessment time and ID. Historical spending is shown separately by currency using the value of ordered, partially received and received purchase orders. It is a proxy for purchasing activity and does not establish actual payments. It has no score weight.

### Sorting and filtering

The list accepts `sort=score` (default), `price`, `lead_time`, `performance` or `name`. Score and performance sort highest first. Price and lead time sort lowest first. Missing values appear last. Filter with `q` for name, `category`, `status` (`active` or `inactive`) and `risk` (`low`, `medium`, `high` or `unknown`). Use `limit` (1–100) and `offset` for pagination.

The calculation is in `app/services/supplier_comparison_service.py`. Response definitions are in `app/schemas/supplier_comparison.py`, and the routes are in `app/routers/suppliers.py`. No database migration is needed for this stage.

## Rule-based risk detection

The risk service checks stored demo records against fixed rules. It does not use AI, live supplier feeds or external integrations. Each assessment stores its rule results, evidence, evaluation date and requesting user. Refreshing creates a new record and keeps the earlier history.

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/v1/risks?workspace_id=1` | List assessments |
| GET | `/api/v1/risks/1?workspace_id=1` | View one assessment |
| POST | `/api/v1/risks/assess?workspace_id=1` | Run or refresh an assessment |

Use your demo workspace and supplier IDs. Send `{"supplier_id":1}` in the POST body. Admins and Buyers can assess. Viewers can read. All requests require a session. POST also needs the trusted `Origin` and `X-CSRF-Token` headers. The list accepts `supplier_id`, `level` (`low`, `medium`, `high`, `unknown`), `limit` and `offset`.

### Rules and thresholds

| Rule | Meaning |
|---|---|
| Lead time | Up to 14 days is low, 15–30 medium, over 30 high. Missing days are unknown. |
| Performance | A score of 90–100 is low, 75–89 medium, below 75 high. A missing score is unknown. |
| Supplier status | Inactive is high. Active alone gives no risk signal. |
| Completeness | Missing name, category, lead time or score is unknown. Complete information is low for this rule only. |
| Quotation validity | An open quotation past its validity date is medium. All open quotations valid today or later is low. No open quotes or missing dates make this unknown unless an expired quote is already found. |
| Order cancellations | Among ordered, partially received, received and cancelled orders, at least 50% cancelled is high, 25% to under 50% medium, under 25% low. Fewer than three such records is unknown. |

Open quotations have status `received` or `under_review`. Dates are compared to the current UTC date. Cancellation counts include cancelled orders even if they were cancelled before ordering. The records do not contain promised delivery dates, so the service does not infer delivery lateness.

The overall level is the highest known severity across the rules. Unknown results do not raise or lower it. If every rule is unknown, the overall result is unknown. A low overall result can still have unknown rules, so review the explanations before making a decision.

Older fictional seed assessments remain available with `details: null` when they have no rule breakdown. New assessments use `rule_code: rules_v1`. The supplier comparison uses the latest stored assessment, including a new rule-based result.

The implementation is in `app/services/risk_service.py`, with response rules in `app/schemas/risk.py` and routes in `app/routers/risks.py`. Apply the database migration from the backend folder with `.\.venv\Scripts\python.exe -m alembic upgrade head`.

## Dashboard and settings APIs

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/v1/dashboard/summary?workspace_id=1` | Counts, values and recent records |
| GET | `/api/v1/dashboard/activity?workspace_id=1` | Recent recorded activity |
| GET | `/api/v1/settings/profile` | View your own profile |
| PATCH | `/api/v1/settings/profile` | Update your display name |
| GET | `/api/v1/settings/workspace?workspace_id=1` | View workspace information |
| PATCH | `/api/v1/settings/workspace?workspace_id=1` | Admin-only workspace name update |

Replace the example workspace ID with your demo workspace ID. All endpoints require a login session. Workspace endpoints require membership. PATCH requests also require the trusted `Origin` and `X-CSRF-Token` headers.

### Dashboard figures

The summary counts suppliers, BOMs and their items, quotations and orders directly from the workspace database. It shows the five most recently created quotations and orders. Risk counts use the latest assessment per supplier. Suppliers without an assessment count as unknown.

Order values are integer minor units, grouped by currency. The full value includes every order status, including cancelled orders. The separate approved-or-later value includes approved, ordered, partially received and received orders. Neither figure represents actual payments. No currencies are converted.

The procurement section counts open quotations, orders pending approval and orders awaiting receipt. Activity includes quotation and order creation, risk assessments and recorded order status or date changes. Use `limit` from 1 to 100 to control the number of activity entries.

### Settings

Send `{"name":"Demo Buyer"}` to the profile PATCH endpoint to change your own display name. The email is read-only. Passwords and session data are never returned by settings endpoints. Every role may edit its own name.

Send `{"name":"Demo Workspace"}` to the workspace PATCH endpoint. Only an Admin of that workspace may change its name. The API validates names and rejects extra fields. Workspace settings currently consist of the workspace name.

Dashboard routes and calculations live in `app/routers/dashboard.py` and `app/services/dashboard_service.py`. Settings routes and validation live in `app/routers/settings.py` and `app/schemas/settings.py`.

## Optional settings

The defaults work locally without a settings file. To customize them, copy `.env.example` to `.env` in this folder and edit it. `DATABASE_URL` can override the default database location. `FRONTEND_ORIGINS` lists allowed browser origins as a JSON array.

## Integrated frontend

Run `npm.cmd run dev` from the project root while the backend is running. Sign in with a provisioned demo account. The React pages use the API for workspace records, sessions and settings. The assistant page contains prewritten guides only. See the [project README](../README.md) for setup and testing commands.
