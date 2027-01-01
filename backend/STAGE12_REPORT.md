# Stage 12 verification report

## Results

The complete suite passed **105 tests**, with **0 failures** and **0 errors**. Tests ran with warnings treated as errors. Two Stage 12 tests cover application startup and the complete procurement workflow.

The workflow used fictional accounts and a temporary, migrated SQLite database. It logged in as Admin, Buyer and Viewer, created and updated a supplier, previewed and imported a CSV BOM, created and accepted a quotation, created and advanced an order, compared suppliers, assessed risk, checked the dashboard and updated permitted settings. The test also checked duplicate order rejection, logout and expired sessions. Separate tests covered Excel uploads and other edge cases.

## Security checks

Automated tests covered login, password hashing, session expiration and logout, cookie flags, CSRF and origin checks, role permissions, workspace isolation, input validation and upload limits. Tests also checked rejection of unsafe Excel content and that authentication and settings validation do not return submitted passwords. SQLite foreign keys were tested on temporary databases.

These checks are application tests. They do not constitute a penetration test or production security certification.

## Existing demo database

The read-only verification script reported the current migration at head, a successful SQLite integrity check, zero foreign-key errors, zero duplicate groups for the checked keys, zero invalid integer prices and zero mismatched quotation/order snapshots. The same counts were observed before and after the suite.

The database contained 1 workspace, 5 suppliers, 2 BOMs, 5 BOM items, 5 quotations, 5 quotation items, 3 orders, 3 order items and 5 risk assessments. No demo data was deleted or reseeded during verification.

Money calculation tests covered fractional quantities and rounding in integer minor units. Snapshot checks compare stored descriptions, quantities, units and prices to the linked quotation lines.

## Startup and code checks

Python compilation, dependency checks and the Alembic schema check passed. The running local server returned HTTP 200 for `/health`, `/docs` and `/openapi.json`. The startup test also checked the documented API routes and methods.

The initial startup test used a test client that emitted a dependency deprecation warning under strict warning settings. The test was changed to use the existing HTTPX ASGI client and application lifespan. The full suite then passed. No application behavior change was needed.

## Frontend preservation

SHA-256 hashes of 14 frontend and root configuration files matched before and after this stage. No frontend files were edited. This comparison covers the files present during Stage 12. The workspace has no Git repository available for checking earlier history.

## Limits

The tests exercise local SQLite and fictional data. They do not verify production deployment, real supplier connections, performance under load or frontend integration. The frontend remains unconnected. The read-only verification script checks the default `data/procureai.db` file.

## Run locally in PowerShell

```powershell
cd C:\Users\sushmitha\OneDrive\Documents\ProcureAI\backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m scripts.verify_database
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open [API documentation](http://127.0.0.1:8000/docs) or [health check](http://127.0.0.1:8000/health) while the server is running. If the port is already in use, use the existing server or stop it with Ctrl+C before starting another.
