# API reference

The local API is available at `http://127.0.0.1:8000`. Start Uvicorn first, then open [interactive documentation](http://127.0.0.1:8000/docs) or [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) for the current request and response schemas.

## Authentication and conventions

`/health` is public. Login requires a trusted `Origin` header and returns a user, memberships and a CSRF token. The server also sets an HttpOnly session cookie. Keep the cookie and token private. All other API routes require that session cookie.

For workspace routes, send `workspace_id` as a query parameter, for example `?workspace_id=1`. The authentication access route instead takes the workspace ID in its path. Profile routes apply to the signed-in user and do not need a workspace ID.

For POST and PATCH after login, send the trusted `Origin` and `X-CSRF-Token` headers along with the cookie. Login requires `Origin` but no CSRF token. The default trusted origins include `http://127.0.0.1:8000` and `http://127.0.0.1:5173`.

| Role | Access |
|---|---|
| Admin | Read workspace records, manage suppliers and workspace settings, write procurement records, assess risks and approve orders |
| Buyer | Read workspace records, write BOMs, quotations and orders, and assess risks |
| Viewer | Read workspace records |

All roles can view and update their own display name. Only an Admin can change the workspace name or approve an order. Buyers cannot manage suppliers. Cancelling an approved or ordered order also requires an Admin.

List responses generally contain `items`, `total`, `offset` and `limit`. Pagination defaults to offset 0 and limit 20, with a maximum limit of 100. Typical errors include 401 for an invalid session, 403 for permission or CSRF failure, 404 for inaccessible records, 409 for a conflicting state, 422 for invalid input and 429 for login rate limits.

## Health and authentication

| Method | Endpoint | Access | Fields and response |
|---|---|---|---|
| GET | `/health` | Public | Returns service and database status, or 503 if the database is unavailable |
| POST | `/api/v1/auth/login` | Trusted origin | JSON `email`, `password`. Sets cookie and returns `user`, `csrf_token` |
| GET | `/api/v1/auth/me` | Session | Returns user profile and workspace memberships |
| GET | `/api/v1/auth/csrf` | Session | Returns the current CSRF token |
| POST | `/api/v1/auth/logout` | Session + CSRF | Invalidates the session and returns 204 |
| GET | `/api/v1/auth/workspaces/{workspace_id}/access` | Workspace member | Returns the role and permissions for the workspace |

## Suppliers

All routes require workspace membership. All roles can read. Admins can create and update.

| Method | Endpoint | Fields and response |
|---|---|---|
| GET | `/api/v1/suppliers` | Optional `q`, `category`, `status`, `offset`, `limit`. Returns a page of suppliers |
| POST | `/api/v1/suppliers` | JSON `name`, `category`, optional `lead_days`, `score`, `status`. Returns the new supplier, 201 |
| GET | `/api/v1/suppliers/{id}` | Returns supplier details |
| PATCH | `/api/v1/suppliers/{id}` | Send fields to change. `status: "inactive"` preserves history |

Supplier status is `active` or `inactive`. Lead days must be nonnegative and score must be 0–100 when provided.

## Supplier comparison

All workspace members can read. These endpoints use stored records only.

| Method | Endpoint | Fields and response |
|---|---|---|
| GET | `/api/v1/suppliers/comparison` | Optional `quotation_id`, `q`, `category`, `status`, `risk`, `sort`, `offset`, `limit`. Returns scores, components, coverage and method |
| GET | `/api/v1/suppliers/{id}/comparison` | Optional `quotation_id`. Returns one supplier with the same scoring baseline |

The reference quotation defines comparable lines and currency. Without it, price is unavailable. Price, lead time, performance and risk weights are 40, 25, 25 and 10. Missing components are excluded and coverage is reported. Historical order value is shown by currency as context and has no score weight. See the [backend guide](../backend/README.md#supplier-comparison-api) for formulas and sorting options.

## Bills of materials

All routes require workspace membership. Admins and Buyers can preview and import. Viewers can read.

| Method | Endpoint | Fields and response |
|---|---|---|
| POST | `/api/v1/boms/preview` | Multipart form field `file` containing CSV or XLSX. Returns rows, errors, `valid` and a token for valid previews |
| POST | `/api/v1/boms/import` | JSON `name`, `preview_token`. Returns the saved BOM and items, 201 |
| GET | `/api/v1/boms` | Optional `offset`, `limit`. Returns a page of BOM summaries |
| GET | `/api/v1/boms/{id}` | Returns a BOM and its items |

The first row needs `name` and `quantity`. `unit` is optional and defaults to `pcs`. Files are limited to 5 MiB, 2,000 data rows and 32 columns. Quantities must be positive with at most four decimal places. Formulas, macros and unsafe Excel archives are rejected. A valid preview token expires after 15 minutes and can be used once by its creator in the same workspace.

## Quotations

All roles can read. Admins and Buyers can write.

| Method | Endpoint | Fields and response |
|---|---|---|
| GET | `/api/v1/quotations` | Optional `offset`, `limit`. Returns quotation summaries |
| POST | `/api/v1/quotations` | JSON `reference`, `supplier_id`, `date`, `items`, optional `bom_id`, `currency`, `valid_until`. Returns a draft, 201 |
| GET | `/api/v1/quotations/{id}` | Returns quotation details and line totals |
| PATCH | `/api/v1/quotations/{id}` | Update draft reference, date, validity, currency or items. Returns the updated quotation |
| POST | `/api/v1/quotations/{id}/status` | JSON `status`. Returns the updated quotation |

Each item has `description`, `quantity`, `unit_price_minor`, optional `unit` and `bom_item_id`. Send quantities as decimal strings or integers. Prices are integer minor units. Supported currencies are USD, EUR, GBP, INR, CAD and AUD. Line totals round half up and the quotation total sums the lines. A linked BOM item must belong to the selected BOM.

The workflow is `draft` → `received` → `under_review` → `accepted` or `rejected`. Only drafts can be edited. Replacing `items` replaces the full line list. Changing currency requires new items.

## Purchase orders

All roles can read. Admins and Buyers can write. Approval requires an Admin.

| Method | Endpoint | Fields and response |
|---|---|---|
| GET | `/api/v1/purchase-orders` | Optional `offset`, `limit`. Returns order summaries |
| POST | `/api/v1/purchase-orders` | JSON `quotation_id`, optional `supplier_id`, `date`. Returns a draft copied from an accepted quote, 201 |
| GET | `/api/v1/purchase-orders/{id}` | Returns the order and copied lines |
| PATCH | `/api/v1/purchase-orders/{id}` | JSON `date` for a draft. Returns the updated order |
| POST | `/api/v1/purchase-orders/{id}/status` | JSON `status`. Returns the updated order |

The usual path is `draft` → `pending_approval` → `approved` → `ordered` → `partially_received` → `received`. An ordered record can go directly to received. Cancellation is allowed from draft, pending approval, approved or ordered, with Admin approval required for the last two. A quotation can produce one order. All orders are internal records and no supplier is contacted.

## Risks

All roles can read. Admins and Buyers can assess.

| Method | Endpoint | Fields and response |
|---|---|---|
| GET | `/api/v1/risks` | Optional `supplier_id`, `level`, `offset`, `limit`. Returns assessment history |
| GET | `/api/v1/risks/{id}` | Returns one assessment with its stored explanations when available |
| POST | `/api/v1/risks/assess` | JSON `supplier_id`. Creates a new assessment, 201 |

Levels are `low`, `medium`, `high` and `unknown`. Fixed rules examine lead time, performance, status, completeness, open quotation validity and order cancellation history. The overall level is the highest known severity. See the [backend guide](../backend/README.md#rule-based-risk-detection) for thresholds. Legacy demo assessments can lack a rule breakdown.

## Dashboard and settings

All workspace members can read dashboard and workspace information. Profile routes apply to the current user. Only workspace Admins can update workspace settings.

| Method | Endpoint | Fields and response |
|---|---|---|
| GET | `/api/v1/dashboard/summary` | Returns database counts, recent records, risk levels and order values by currency |
| GET | `/api/v1/dashboard/activity` | Optional `limit`. Returns recent recorded activity |
| GET | `/api/v1/settings/profile` | Returns current user ID, name and email |
| PATCH | `/api/v1/settings/profile` | JSON `name`. Returns the updated profile |
| GET | `/api/v1/settings/workspace` | Returns workspace name, timestamps and caller role |
| PATCH | `/api/v1/settings/workspace` | JSON `name`. Returns the updated workspace |

## Try a read-only request in PowerShell

Create demo accounts first. Start the backend, then use a second terminal. The credential prompt keeps the password out of command history.

```powershell
$credentials = Get-Credential -UserName "admin@procureai.example" -Message "Enter your demo password"
$origin = @{ Origin = "http://127.0.0.1:8000" }
$body = @{ email = $credentials.UserName; password = $credentials.GetNetworkCredential().Password } | ConvertTo-Json
$login = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/auth/login" -Method Post -Headers $origin -ContentType "application/json" -Body $body -SessionVariable session
Remove-Variable body, credentials
$workspaceId = $login.user.memberships[0].workspace_id
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/dashboard/summary?workspace_id=$workspaceId" -WebSession $session
$headers = @{ Origin = $origin.Origin; "X-CSRF-Token" = $login.csrf_token }
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/auth/logout" -Method Post -Headers $headers -WebSession $session
Remove-Variable login, session, headers
```
