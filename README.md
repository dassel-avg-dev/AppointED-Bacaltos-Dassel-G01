# AppointED

Django faculty–student appointment scheduling system.

- **Live Deployment**: [https://appointed.onrender.com](https://appointed.onrender.com)
- **GitHub Repository**: [https://github.com/dassel-avg-dev/AppointED-Bacaltos-Dassel-G01](https://github.com/dassel-avg-dev/AppointED-Bacaltos-Dassel-G01)
- **Software Requirements Specification (SRS)**: `docs/AppointED-Bacaltos-Dassel-G01-SRS.pdf`

## Features

- **Accounts & Roles (`STUDENT`, `FACULTY`, `ADMIN`)**: Email-based login, registration with role and department selection, self-service profile editing, and custom Admin Panel (`/panel/`) plus classic Django Admin (`/admin/`) for administrators.
- **Campus Email Guardrail**: New registrations, profile edits, and admin user creation/updates require `.edu` or `.uni` campus email domains (e.g., `.edu`, `.edu.ph`, `.uni.edu`). Pre-provisioned `@demo.test` seeded accounts remain valid for login and unchanged profile edits.
- **Faculty Slot Management**: Create, edit, and delete future non-overlapping time slots; approve, cancel, or complete appointments (completion allowed after the slot ends).
- **Student Booking**: Search and filter faculty by department in the Faculty Directory, view open slot counts, and book available slots with an appointment type and purpose.
- **History & Status Timeline**: Filterable appointment history (by status, type, and search query) and a detail view displaying the full status change log.
- **Database Resilience**: Automatic Supabase/PostgreSQL to local SQLite (`db.sqlite3`) fallback when `DATABASE_URL` / `DB_*` is missing, invalid, or unreachable locally (disabled on Render where `RENDER` or `RENDER_EXTERNAL_HOSTNAME` is set).
- **UI**: Dedicated light/dark design system (`static/css/appointed.css`) with progressive jQuery 3.7.1 CDN enhancements and pure-CSS fallbacks.

## Demo & Test Accounts

Seeded demo accounts (created via `python manage.py seed_demo`) use password `demo12345`:

| Role | Email | Password |
| :--- | :--- | :--- |
| Admin | `admin@demo.test` | `demo12345` |
| Faculty | `santos@demo.test` | `demo12345` |
| Student | `student1@demo.test` | `demo12345` |

> **Note**: `@demo.test` accounts are pre-provisioned for demo/testing. New account registrations and email edits require a `.edu` or `.uni` campus email domain.

## Setup (Local)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # set DEBUG=True locally; set DATABASE_URL for Supabase or omit for SQLite
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### Demo Data

Populate sample admin, faculty, student accounts, departments, appointment types, time slots, and appointments (password `demo12345`):

```powershell
python manage.py seed_demo
```

## Tests

Run the full Django test suite (109 tests across `accounts`, `scheduling`, `admin_panel`, and `config`). To force local SQLite in PowerShell without touching `.env`:

```powershell
$env:DATABASE_URL="sqlite:///db.sqlite3"
.\venv\Scripts\python.exe manage.py test
```

Run with verbose output or target a specific module:

```powershell
.\venv\Scripts\python.exe manage.py test -v 2
.\venv\Scripts\python.exe manage.py test scheduling.tests.test_hardening
.\venv\Scripts\python.exe manage.py test admin_panel.tests.test_admin_panel
```

## Deployment (Supabase + Render)

1. **Database (Supabase)**: In Supabase **Connect**, copy the **Session pooler** URI (port `5432`, ending in `?sslmode=require`; do not use the Transaction pooler on port `6543` for Django migrations).
2. **Web Service (Render)**: Create a **Blueprint** from this repository using `render.yaml` (or a manual Python 3 Web Service, which reads `.python-version` = `3.12.8` and health check `/health/`):
   - **Build command**: `./build.sh` (runs `pip install -r requirements.txt`, `collectstatic --no-input`, `migrate --no-input`, and optional `createsuperuser --noinput || true`)
   - **Start command**: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`
3. **Environment Variables**: Set `DATABASE_URL` and a strong random `SECRET_KEY` in the Render dashboard (`render.yaml` auto-generates `SECRET_KEY` and sets `DEBUG=False`). When `DEBUG=False`, Django refuses to start with a placeholder `SECRET_KEY` and automatically enables SSL redirect, `Secure` cookies, and proxy SSL detection while keeping HSTS (`SECURE_HSTS_SECONDS=0`) off by default on `*.onrender.com`.
4. **Static Files & Data**: Static assets (`static/css/appointed.css`, admin CSS, SVG logos) are served by WhiteNoise. Provision the initial admin or demo data against Supabase using `python manage.py createsuperuser` or `python manage.py seed_demo`.
