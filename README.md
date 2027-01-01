# ProcureAI

**Smart Procurement, Simplified**

ProcureAI is a local college-project demonstration of a workspace-based procurement platform. It brings bills of materials (BOMs), suppliers, quotations, purchase orders and risk assessments into one interface.

## Problem and solution

Procurement teams often maintain material lists, supplier information and quotations in separate files. ProcureAI demonstrates a shared record system with validated imports, traceable order decisions and explainable comparisons.

## Features

| Page | Behavior |
|---|---|
| Login | Server-side sessions with HttpOnly cookies |
| Dashboard | Database-backed summary and recent activity |
| Suppliers | Search, filter, view and manage records according to role |
| BOM Upload | Preview and import validated CSV or XLSX files |
| Quotations | Create and edit drafts, review lines and change status |
| Purchase Orders | Create internal orders from accepted quotations and track approval and receipt |
| Supplier Comparison | Stored-data comparisons with fixed scoring rules and missing-data explanations |
| Risk Detection | Stored rule-based assessments with explanations |
| Settings | Update your display name and, as an Admin, the workspace name |
| AI Assistant | Prewritten guides only. No AI service is connected |

## Architecture

```text
Browser → React / Vite → API client → FastAPI
                                     ↓
                        permissions and services
                                     ↓
                            SQLAlchemy / SQLite
```

The browser sends session cookies with API requests. The API client supplies CSRF protection for writes. FastAPI checks workspace membership and permissions. Alembic manages database migrations.

## Technology and folders

| Layer | Technology |
|---|---|
| Frontend | React, JavaScript, Vite, Tailwind CSS, Lucide React |
| Backend | Python, FastAPI, Pydantic |
| Database | SQLite, SQLAlchemy, Alembic |
| Tests | pytest, Node.js test runner |

```text
ProcureAI/
  src/                 React pages, API clients and session handling
  backend/
    app/               Routes, models, schemas and services
    migrations/        Database revisions
    scripts/           Demo seeding and read-only verification
    tests/             Backend and API client tests
    data/              Local database (ignored by Git)
  docs/                Setup and API reference
  package.json         Frontend commands
  vite.config.js       Vite configuration
```

## Screenshots

| View | Placeholder |
|---|---|
| Dashboard | Add a dashboard screenshot |
| BOM Upload | Add a preview screenshot |
| Supplier Comparison | Add a comparison screenshot |

## Windows PowerShell setup

Install Python 3.13 and Node.js 20.19+ on the 20.x line or 22.12+ on a supported newer line. Open PowerShell in the project root. Replace the path if needed.

```powershell
cd C:\Users\sushmitha\OneDrive\Documents\ProcureAI
python --version
node --version
npm.cmd --version
npm.cmd ci
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Skip creating the virtual environment if an existing one works. The default database is `backend/data/procureai.db`. Back up important local data before changing migrations.

### Set up fictional accounts and records

From `backend`, run the following commands. The account script prompts for a private password and confirmation. Existing accounts are left unchanged.

```powershell
.\.venv\Scripts\python.exe -m scripts.seed_demo_accounts
.\.venv\Scripts\python.exe -m scripts.seed_demo_data
```

Use `admin@procureai.example`, `buyer@procureai.example` or `viewer@procureai.example` with the password you chose. These accounts are for local demonstrations. Never commit passwords, session cookies or CSRF tokens.

### Run both servers

In the first PowerShell window, from `backend`

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In a second PowerShell window

```powershell
cd C:\Users\sushmitha\OneDrive\Documents\ProcureAI
npm.cmd run dev
```

Open [the frontend](http://127.0.0.1:5173), [API documentation](http://127.0.0.1:8000/docs) or [health check](http://127.0.0.1:8000/health). Keep both terminals running. Use the same hostname throughout.

The frontend defaults to `http://127.0.0.1:8000`. To override it, create a root `.env.local` containing `VITE_API_BASE_URL=http://127.0.0.1:8000` and restart Vite. The backend allows the local frontend origins by default. See the setup guide for configuration details.

## Tests

From `backend`

```powershell
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m scripts.verify_database
.\.venv\Scripts\python.exe -m pip check
```

The database verification script checks the default database read-only. The backend tests use temporary databases.

From the project root

```powershell
$tests = @(Get-ChildItem backend/tests -Filter '*.test.mjs' | ForEach-Object FullName)
node --test @tests
npm.cmd run build
```

## Guides and limitations

- [Free-tier deployment checklist](docs/FREE_TIER_DEPLOYMENT.md)

- [Developer setup](docs/DEVELOPER_SETUP.md)
- [API reference](docs/API.md)
- [Backend guide](backend/README.md)

Supplier information is fictional demo data. Comparisons use stored data and fixed rules. Risk detection is rule-based. Purchase orders are internal records and are never sent to suppliers. There are no live supplier integrations or connected AI services. Production deployment and load testing have not been completed.
