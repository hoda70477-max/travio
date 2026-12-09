# TRAVIO - Smart Flight Booking Platform

University project. Django REST backend + PostgreSQL. **The React frontend has not been started yet.**

## Status (honest)

| Area | State |
|---|---|
| Framework-free business rules (money, pricing, state machines, refunds, documents, PNR, tickets, simulated gateway, seed generator, ranking) | **Verified**: 91 unit tests pass |
| Phase 2 backend (auth, roles, airlines, airports, flights, fares, search, airline portal, seed command) | **Verified by you**: 171 tests passed on your machine against PostgreSQL |
| Phase 3 backend (passengers, pricing quote, bookings, simulated payments, receipts, cancellation + refund estimate, airline-cancellation handling, notifications, audit log, airline/admin booking views) | **Written, never run.** Static checks pass; 91 new API test cases written but not executed; migrations not yet generated |
| Travel documents, flight-modification requests, admin user management, complaints | **Not started** |
| React frontend (all 18 requested pages) | **Not started** |

The first run of Phase 3 may show a few small errors. Send me the exact output and I will fix them.

## Run the backend (Windows PowerShell)

If you already have Phase 2 running, see `docs/PHASE3_APPLY.md` first (it explains how to add Phase 3 without touching your database or your fixes).

```powershell
# repo root
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1                       # if blocked: Set-ExecutionPolicy -Scope Process Bypass
pip install -r backend\requirements\dev.txt
Copy-Item .env.example .env                        # then edit: DJANGO_SECRET_KEY, POSTGRES_* (never commit .env)
cd backend
python manage.py check
python manage.py makemigrations                    # creates migrations for the NEW apps only; commit them
python manage.py migrate                           # additive: creates new tables, never deletes data
python manage.py seed_demo --password "ChooseAStrongDemoPassword1!"
python manage.py runserver
```

* API docs (Swagger): http://127.0.0.1:8000/api/v1/docs/
* Django admin: http://127.0.0.1:8000/django-admin/  (`python manage.py createsuperuser`)
* Free seats held by unpaid bookings: `python manage.py expire_bookings` (also runs automatically whenever someone books).
  To run it every few minutes, create a Windows Task Scheduler task that executes it, or ignore it for local demos.

Demo accounts (password = the one you passed to `seed_demo`): `admin@travio.demo`, `passenger@travio.demo`,
`staff.x1@travio.demo` ... `staff.x8@travio.demo` (airline staff, one per fictional airline).

## Run the tests

```powershell
cd backend
python -m unittest discover -s apps -t . -v      # 91 framework-free unit tests, no Django needed
pytest                                           # everything (unit + 179 API test cases; 1 skipped on SQLite)
$env:TRAVIO_TEST_DB = "postgres"; pytest         # same against PostgreSQL, incl. the concurrent last-seat test
python ..\scripts\check_names.py apps config tests integrations manage.py
python ..\scripts\check_imports.py .
```

`test_platform.py::test_no_model_changes_are_missing_a_migration` fails until `makemigrations` has been run and
the new migration files exist.

## What a passenger can do today (API)

Register and sign in -> search flights -> see the full price (base fare, taxes, service fee, baggage, payment fee, every
line marked confirmed/estimated/unavailable) -> save travellers -> book (server-priced, seats held 30 minutes) -> pay with
the **simulated** gateway -> receive a confirmation, e-ticket and receipt -> list bookings -> see the refund calculation ->
cancel and get a simulated refund. If an airline cancels a flight, affected passengers are notified, their bookings become
`DISRUPTED`, and they can claim a full refund. Airline staff manage their own flights and see their bookings; administrators
manage airlines and monitor all bookings.

## Simulated vs real

All flights, fares, baggage prices, airline policies, payments, refunds, e-tickets and receipts are **simulated**; every
relevant API response says so. The demo airlines are **fictional**. No card data is accepted or stored anywhere (the payment
API has no card fields, and the gateway refuses card-number-like text). Document checks (coming) are informational and not
official decisions. The Smart Baggage Guarantee (coming) will be a labelled simulation, not a real guarantee.

## Documentation
* `docs/API.md` - endpoints, authentication flow, error format
* `docs/PROGRESS.md` - verification log, assumptions, limitations, next steps
* `docs/PHASE3_APPLY.md` - how to add Phase 3 to an existing running project
* `docs/requirements/traceability.md` - requirement sources, tiers and phases
