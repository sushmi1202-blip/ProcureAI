# Developer setup

This guide uses Windows PowerShell. Commands assume the project is at `C:\Users\sushmitha\OneDrive\Documents\ProcureAI`. Replace that path if your copy is elsewhere.

## 1. Check the tools

Install Python 3.13 and Node.js 20.19+ on the 20.x line or 22.12+ on a newer supported line. Node includes npm. The project uses Vite 7.

```powershell
python --version
node --version
npm.cmd --version
```

If a command is missing, install the tool and open a new PowerShell window so its location is available.

## 2. Install dependencies

From the project root

```powershell
cd C:\Users\sushmitha\OneDrive\Documents\ProcureAI
npm.cmd ci
cd backend
```

Create the Python environment if it is missing. It keeps Python packages separate from other projects.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Skip the `venv` command if the existing environment is working. You can use its Python executable directly without activating it.

## 3. Review settings

Defaults work for local development. To customize them, copy the example only if `.env` does not already exist.

```powershell
if (!(Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

| Variable | Purpose |
|---|---|
| `APP_NAME` | Name shown in the API documentation |
| `ENVIRONMENT` | `development` or `production` |
| `DATABASE_URL` | Optional SQLAlchemy connection URL. The default is `backend/data/procureai.db` |
| `FRONTEND_ORIGINS` | JSON list of allowed browser origins for CORS |
| `AUTH_TRUSTED_ORIGINS` | JSON list of origins allowed for login and authenticated writes |
| `SESSION_MINUTES` | Session lifetime in minutes, default 60 |
| `LOGIN_EMAIL_LIMIT`, `LOGIN_EMAIL_WINDOW_SECONDS` | Per-email login attempt limit and window |
| `LOGIN_IP_LIMIT`, `LOGIN_IP_WINDOW_SECONDS` | Per-IP login attempt limit and window |

Use absolute paths for custom SQLite URLs. Production mode requires explicit HTTPS origins and enables Secure cookies. Production deployment has not been verified. Keep `.env` and passwords private.

## 4. Initialize the database

From `backend`

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

An upgrade creates or updates the tables. Back up any important database before migrations. Avoid downgrades on data you need to keep.

## 5. Create fictional demo records

From `backend`

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_demo_accounts
.\.venv\Scripts\python.exe -m scripts.seed_demo_data
```

The first command prompts for a 12–128 character password and confirmation. It creates Admin, Buyer and Viewer accounts using the emails `admin@procureai.example`, `buyer@procureai.example` and `viewer@procureai.example`. Existing accounts are left unchanged. The second command adds fictional suppliers, BOMs, quotations, orders and risk examples to `ProcureAI Demo`. It preserves existing edits where possible and stops on conflicting relationships. Both scripts are for development.

## 6. Run both applications

In the first PowerShell window, from `backend`

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In a second PowerShell window

```powershell
cd C:\Users\sushmitha\OneDrive\Documents\ProcureAI
npm.cmd run dev
```

Open `http://127.0.0.1:5173` for the frontend and `http://127.0.0.1:8000/docs` for the API. Both servers must stay running. Sign in with a provisioned demo account. The frontend uses the backend session cookie and loads records for the selected workspace.

The frontend defaults to `http://127.0.0.1:8000`. To override it, add `VITE_API_BASE_URL` to a root `.env.local` and restart Vite. If you change the frontend origin, update the backend's CORS and trusted-origin settings too.

## 7. Test and verify

From `backend`

```powershell
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m scripts.verify_database
.\.venv\Scripts\python.exe -m pip check
```

The tests use temporary databases. The verification script opens the default demo database read-only. It does not check a custom `DATABASE_URL`.

From the project root, build and test the frontend with the following commands.

```powershell
$tests = @(Get-ChildItem backend/tests -Filter '*.test.mjs' | ForEach-Object FullName)
node --test @tests
npm.cmd run build
```

## Common problems

| Symptom | What to check |
|---|---|
| `ERR_CONNECTION_REFUSED` at port 8000 | Start Uvicorn in `backend` and keep the terminal open. Check `/health`. |
| Port already in use | Use the existing server or stop it with Ctrl+C. For Vite, use the URL it prints. |
| Python module not found | Run the requirements install using `.\.venv\Scripts\python.exe` from `backend`. |
| `npm` is blocked by PowerShell | Use `npm.cmd` as shown above. |
| Vite reports an unsupported Node version | Check `node --version` against the Vite 7 requirements. |
| Database tables are missing | Run `alembic upgrade head` using the backend virtual environment. |
| API returns 401 | Sign in and retain the session cookie. Expired sessions require another login. |
| API returns 403 | Check the role, trusted `Origin` and `X-CSRF-Token` for writes. |
| API returns 404 for a workspace | Check the workspace ID and membership. Other workspaces are intentionally hidden. |
| API returns 422 | Check required fields and the response validation details. |
| BOM preview is invalid | Correct the reported rows or file format and preview again. |

See [API reference](API.md) for request fields and permissions.
