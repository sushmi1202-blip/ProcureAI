# Render, Neon and Netlify deployment

This guide prepares a demonstration deployment. No services, accounts or databases are created by the project files. Review provider pricing and quotas before choosing plans. Render Free services may spin down, and their local filesystem is ephemeral. Use Neon PostgreSQL for persistent records.

## 1. Prepare Neon

Create a dedicated Neon project or database branch yourself. In its Connect dialog, copy the **direct** PostgreSQL connection string with TLS enabled. Keep it private. The backend accepts `postgresql://` and `postgres://` URLs and selects psycopg 3 automatically. Use `sslmode=require` or `sslmode=verify-full`. The application limits its SQLAlchemy connection pool to five connections per process.

An empty Neon database is initialized by Alembic when the backend starts. Existing SQLite data is not copied to Neon. Back up existing databases before applying migrations.

For local SQLite, run `python -m alembic upgrade head` from `backend` using the virtual environment's Python. The new price-width revision is a no-op for SQLite because its integers already support the required range.

## 2. Configure Render

The root `render.yaml` describes a Free Python web service with automatic deploys disabled. You can use the blueprint or enter these settings manually.

| Setting | Value |
|---|---|
| Service type | Web Service |
| Runtime | Python |
| Instance | Free |
| Root directory | `backend` |
| Build command | `pip install -r requirements.txt` |
| Start command | `python -m scripts.start_server` |
| Health check | `/health` |

Set these environment variables in the Render dashboard. Replace the example hostname with the exact HTTPS origin of your Netlify site. Do not add a trailing slash.

| Variable | Value |
|---|---|
| `PYTHON_VERSION` | `3.13.3` |
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | Private Neon connection string, including `sslmode=require` |
| `FRONTEND_ORIGINS` | `["https://YOUR-SITE.netlify.app"]` |
| `AUTH_TRUSTED_ORIGINS` | `["https://YOUR-SITE.netlify.app"]` |
| `COOKIE_SAMESITE` | `lax` for the same-origin proxy below, or `none` for direct cross-site requests |

Render supplies `PORT`. Production requires HTTPS origins and PostgreSQL. The server uses Secure, HttpOnly, host-only cookies and validates trusted origins and CSRF on writes. The start command runs forward migrations with a PostgreSQL transaction lock before starting Uvicorn. No demo accounts are seeded at startup.

## 3. Configure Netlify

Use the repository root, build command `npm run build && node scripts/configure-netlify.mjs`, and publish directory `dist`. The checked-in `netlify.toml` provides these settings and Node 22. Set environment variables for the production build.

### Recommended same-origin proxy

This mode avoids relying on third-party cookies between `netlify.app` and `onrender.com`.

| Variable | Value |
|---|---|
| `VITE_API_BASE_URL` | `https://YOUR-SITE.netlify.app` |
| `RENDER_API_ORIGIN` | `https://YOUR-API.onrender.com` |

The build generates an `/api/*` rewrite to Render. The browser sends the session cookie to the Netlify site. Use the same canonical Netlify origin in both Render allowlists. Proxy requests can time out after 26 seconds, including during a cold start. Verify login, logout and uploads in the deployed browser.

### Direct API mode

Set `VITE_API_BASE_URL` to `https://YOUR-API.onrender.com` and leave `RENDER_API_ORIGIN` unset. Set Render `COOKIE_SAMESITE=none`. Some browsers block third-party cookies even with Secure and SameSite=None. A same-origin proxy or custom same-site domains can avoid that limitation.

The `VITE_` value is public and embedded at build time. Rebuild after changing it. Never put a database URL or password in a `VITE_` variable.

## 4. Optional fictional demo provisioning

Only if you intentionally want a dedicated demo database, provision fictional accounts from a trusted local terminal. Use a new PowerShell window, install the backend requirements, and replace the site hostname below. The secure prompt keeps the connection string out of command history. Do not print the environment variable.

```powershell
cd backend
$secret = Read-Host "Neon connection string" -AsSecureString
$env:DATABASE_URL = [System.Net.NetworkCredential]::new("", $secret).Password
$env:ENVIRONMENT = "production"
$env:FRONTEND_ORIGINS = '["https://YOUR-SITE.netlify.app"]'
$env:AUTH_TRUSTED_ORIGINS = '["https://YOUR-SITE.netlify.app"]'
try {
  .\.venv\Scripts\python.exe -m alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw "Migration failed" }
  .\.venv\Scripts\python.exe -m scripts.provision_demo --confirm-demo-database
} finally {
  Remove-Item Env:DATABASE_URL,Env:ENVIRONMENT,Env:FRONTEND_ORIGINS,Env:AUTH_TRUSTED_ORIGINS -ErrorAction SilentlyContinue
  Remove-Variable secret -ErrorAction SilentlyContinue
}
```

The script asks for a private demo password and confirmation. It creates fictional accounts and records only when explicitly run. Existing accounts are left unchanged. Close the terminal afterward. Do not publish the password or share privileged demo accounts publicly. For public demonstrations, use an isolated database and restrict access appropriately.

## 5. Verify manually

1. Review the Render logs for successful migrations and open `https://YOUR-API.onrender.com/health`.
2. Build the Netlify site after setting its environment variables.
3. Sign in with a provisioned fictional account and check dashboard data, permissions and logout.
4. Check a CSV preview and a protected write. If login fails, inspect the exact origin, cookie policy and browser network status.
5. Keep the local SQLite default for development. Do not set `ENVIRONMENT=production` in your normal local environment.

## References

- [Render FastAPI](https://render.com/docs/deploy-fastapi)
- [Render Free limitations](https://render.com/docs/free)
- [Neon SQLAlchemy](https://neon.com/docs/guides/sqlalchemy)
- [Neon TLS](https://neon.com/docs/connect/connect-securely)
- [Netlify Vite](https://docs.netlify.com/build/frameworks/framework-setup-guides/vite/)
- [Netlify rewrites](https://docs.netlify.com/manage/routing/redirects/rewrites-proxies/)
