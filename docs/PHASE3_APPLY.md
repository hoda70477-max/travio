# Adding Phase 3 to a project that is already running

Your database (`travio_v2_db`) is never reset or dropped by any of this. Phase 3 only **adds** tables.

## Safest way: overlay + review
1. Commit or back up your current project (`git status` should be clean).
2. Extract `travio-phase3-overlay.zip` over the repository root. It contains only new and changed files.
3. Review the changed shared files with `git diff`. The edits are small and described below, so if you changed any of
   them yourself, merge by hand instead of overwriting.
4. Activate your virtual environment, then from `backend`: `python manage.py makemigrations`, `python manage.py migrate`,
   `python manage.py check`, `pytest`.

Alternatively apply `phase3.patch` (made against the Phase 2 code you received): `git apply --check phase3.patch` then `git apply phase3.patch`.

## The only existing files that changed
| File | Change |
|---|---|
| `backend/config/settings/base.py` | 6 apps added to `INSTALLED_APPS`; `TRAVIO_FEES` gained `PAYMENT_FEE_CARD` and `PLATFORM_CANCELLATION_FEE`; new `TRAVIO_BOOKING`, `TRAVIO_CANCELLATION_POLICY`, `TRAVIO_SIMULATION_CONTROLS` |
| `backend/config/settings/prod.py` | `TRAVIO_SIMULATION_CONTROLS = False` |
| `backend/config/api_urls.py` | 4 more `include(...)` lines |
| `backend/apps/catalog/api/views.py` | the flight `cancel` action also calls `disrupt_flight_bookings` (inside one transaction) and returns a `disruption` summary |
| `backend/apps/catalog/services.py` | docstring only |
| `backend/apps/bookings/domain.py`, `backend/apps/pricing/rules.py` | functions appended (`generate_ticket_number`, `passenger_age`, `payment_fee_rule`); nothing removed |
| `backend/apps/bookings/tests/test_domain.py` | tests appended |
| `backend/tests/helpers.py`, `backend/tests/conftest.py` | helpers and fixtures added; existing ones keep working |

New apps: `passengers`, `bookings`, `payments`, `servicing`, `notifications`, `audit`; new package `integrations/payments`.
No existing migration is modified. `makemigrations` creates new migration files for the new apps only.
