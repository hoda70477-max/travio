# Progress and verification log

## Done and verified
* **Phase 1, domain layer**: money, fees, pricing, state machines, refunds, documents, PNR. Unit-tested.
* **Phase 2, Django backend**: verified by the project owner on Windows with PostgreSQL 18 and Django 5.2: 171 tests passed
  (83 unit + 88 API), migrations applied to `travio_v2_db`, server running.

## Phase 3 (this delivery): written, NOT executed
The build sandbox still has no Django, PostgreSQL, npm or network, so none of the Django code below could be run here.

| Check | Result |
|---|---|
| Framework-free unit tests (`python -m unittest discover -s apps -t .`) | **91 pass** (83 earlier + 8 new: simulated gateway, ticket numbers, passenger age) |
| All files compile | **Yes** |
| Static undefined-name check (`scripts/check_names.py`, proven to catch a planted bug) | **Clean** |
| Every project-internal import resolves (`scripts/check_imports.py`) | **Clean** |
| Module-level import cycles | **None** (120 modules, strongly-connected-component analysis) |
| `manage.py check`, `makemigrations`, `migrate` | **Not run** |
| 91 new API test cases (179 API cases in total; 1 PostgreSQL-only concurrency test) | **Written, not run** |

### Implemented in Phase 3 (all server-side; the client never supplies a price)
* **Passengers**: saved travellers separate from the account; validation; cannot be deleted while on a booking.
* **Pricing quote** (`/pricing/quote/`): public, itemised, certainty-flagged, uses the existing pricing engine.
* **Bookings**: server-computed totals, immutable price snapshot, PNR, status history, 30-minute seat hold, row-locked
  inventory (`select_for_update`), duplicate-booking and double-submit (`Idempotency-Key`) protection, minimum age, booking
  cut-off 2 hours before departure, expiry of unpaid holds (`expire_bookings` command and automatic on every booking).
* **Payments (simulated)**: one gateway implementation (`integrations/payments/simulated.py`); idempotent pay endpoint; failed
  payments keep the seats and can be retried; append-only ledger; receipts; no card fields anywhere.
* **Cancellation and refunds**: the documented formula, penalty tiers from settings, "expected amount" confirmation, refund
  lifecycle `REQUESTED -> PROCESSING -> COMPLETED/FAILED`, payment becomes `PARTIALLY_REFUNDED` or `REFUNDED`, seats returned,
  full history kept.
* **Airline cancels a flight**: bookings become `DISRUPTED` (paid) or `CANCELLED` (unpaid), passengers are notified, a full-refund
  request is prepared, and the passenger can accept it. Everything runs in one transaction with the flight cancellation.
* **Notifications** (in-app) and an **audit log** (admin-visible, append-only).
* **Airline staff** see bookings on their own flights only, without birth dates or contact details; **administrators** can
  list and filter all bookings.

### Likely first-run issues (check these first)
1. `makemigrations` must run before `migrate`/`pytest`; `test_no_model_changes_are_missing_a_migration` fails until then.
2. drf-spectacular warnings are fine; an exception in `/api/v1/schema/` would fail `test_openapi_schema_is_generated...`.
3. Tests that compare money rely on `ROUND_HALF_UP` (e.g. 125.00 x 2.5% = 3.125 -> 3.13).
4. If an existing local fix touches `settings/base.py`, `api_urls.py` or `catalog/api/views.py`, merge by hand (see `PHASE3_APPLY.md`).

## Assumptions in force (tell me to change any)
1. Net refund is floored at 0.00; airline-initiated cancellations refund everything paid, including service/payment/baggage fees.
2. Passenger-initiated cancellations do not refund service, payment or baggage fees.
3. Seats are held 30 minutes for unpaid bookings; booking closes 2 hours before departure; minimum passenger age 12 (no child/infant fares yet).
4. One payment method (simulated card) with a 2.5% simulated fee; the fee is included in the total before payment.
5. Direct flights, one-way, one fare (cabin) per booking.
6. Notifications are in-app only; no email is sent.
7. Refresh-token cookie + in-memory access token + CSRF on refresh/logout (unchanged from Phase 2).

## Known limitations (deliberate and documented)
* Airline-cancelled passengers can take a refund but **cannot rebook** yet (needs the modification module).
* `TRAVIO_SIMULATION_CONTROLS` lets the demo choose "declined" outcomes; it is forced off in `prod.py`.
* Refresh-token reuse detection is basic (Phase 2 note); `prod.py` has never been exercised.
* Admin cannot yet edit penalty tiers or fees in the UI; they live in settings.
* Seat maps, Transit Safety Index, wallets, multi-city and OCR remain deferred.

## Remaining work (not started)
1. Travel documents: requirement rules (simulated dataset), readiness checker, secure upload, admin verification.
2. Flight-modification / rebooking requests; airline-cancellation rebooking options.
3. Smart Baggage Guarantee simulation; complaints; admin user management and analytics.
4. **The entire React frontend** (18 pages), including frontend tests.
5. End-to-end journey test (register -> search -> book -> pay -> cancel) in a browser.
