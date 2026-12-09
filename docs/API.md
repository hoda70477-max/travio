# TRAVIO API (Phase 2)

Base path `/api/v1/`. Interactive docs: `/api/v1/docs/` (Swagger UI), schema: `/api/v1/schema/`.
All flight and price data is **simulated**; responses say so (`is_simulated`, `data_source`).

## Conventions
* JSON only. Timestamps are ISO 8601; stored in UTC, local-time variants are provided where useful.
* Money is a string with two decimals, e.g. `"125.00"`.
* Lists are paginated: `?page=2&page_size=50` (default 20, max 100) -> `{count, next, previous, results}`.
* Errors use `application/problem+json`: `{type, title, status, detail, errors?}`. Field errors are under `errors`.
* Status codes: 400 validation, 401 not signed in, 403 not allowed, 404 not found, 409 state conflict, 429 rate limited.

## Authentication flow (for the React app)
1. At start-up call `GET /auth/csrf/` (sets the readable `csrftoken` cookie).
2. Then call `POST /auth/refresh/` with header `X-CSRFToken: <csrftoken cookie value>`. If the HttpOnly refresh cookie
   exists you get `{access, expires_in, user}` and a rotated cookie; if not you get 401 and show the sign-in page.
3. Keep `access` **in memory only** and send `Authorization: Bearer <access>`. Refresh again before `expires_in` or on a 401.
4. `POST /auth/login/` and `/auth/register/` return the same `{access, expires_in, user}` and set the refresh cookie.
5. `POST /auth/logout/` (needs `X-CSRFToken`) revokes the refresh token and clears the cookie.
The refresh token is never in a response body or in JavaScript-readable storage. In development the Vite dev server
should proxy `/api` to Django so everything is same-origin.

## Endpoints
| Method and path | Who | Purpose |
|---|---|---|
| `GET /health/` | public | Liveness and database check |
| `GET /auth/csrf/` | public | Set the CSRF cookie |
| `POST /auth/register/` | public | Create a PASSENGER account (role cannot be chosen) |
| `POST /auth/login/` | public | Sign in (rate limited) |
| `POST /auth/refresh/` | cookie + CSRF | Rotate the refresh token, get a new access token |
| `POST /auth/logout/` | cookie + CSRF | Revoke the refresh token |
| `POST /auth/password/change/` | signed in | Change password; signs out all sessions |
| `GET, PATCH /users/me/` | signed in | Account and profile (names, phone, nationality, birth date, currency) |
| `GET /airports/?q=` | public | Search airports by code, city or name |
| `GET /airlines/` | public | Active airlines |
| `GET /flights/search/` | public | Search direct flights (see below) |
| `GET /flights/{id}/` | public | Flight with every cabin, baggage allowance and price preview |
| `GET, POST /airline/flights/` | airline staff | List / create flights of **their own** airline (with fares and baggage) |
| `GET, PATCH /airline/flights/{id}/` | airline staff | View / change times and aircraft of a scheduled flight |
| `PUT /airline/flights/{id}/fares/{CABIN}/` | airline staff | Create or replace one cabin's fare and baggage policy |
| `POST /airline/flights/{id}/cancel/` | airline staff | Cancel a scheduled flight (`{reason}`) |
| `GET, POST, PATCH /admin/airlines/` | administrator | Manage airlines (no delete) |
| `POST /admin/airlines/{id}/staff/` | administrator | Create an airline-staff account for that airline |

### Flight search parameters
`origin`, `destination` (IATA), `date` (departure date in the origin airport's local time), `passengers` (1-9),
`cabin` (`ECONOMY|PREMIUM_ECONOMY|BUSINESS|FIRST`), `airline` (comma-separated codes), `min_price`/`max_price`
(per passenger, all-in), `departure_after`/`departure_before` (`HH:MM`, local at origin),
`sort` (`price|duration|departure|arrival`, prefix `-` to reverse).
Each result has `flight`, `fare`, `passengers` and `price_quote`: an itemised quote from the pricing engine whose
lines are flagged `CONFIRMED`, `ESTIMATED` or `UNAVAILABLE` (unavailable lines are never added to totals).

### Bookings, payments and cancellations (Phase 3)
Passenger endpoints need a PASSENGER account. Money amounts are always computed on the server; no request accepts a price.
| Method and path | Purpose |
|---|---|
| `GET, POST /passengers/`, `GET, PATCH, DELETE /passengers/{id}/` | Saved travellers (names as on the passport, birth date, nationality). Delete is refused if the person is on a booking |
| `POST /pricing/quote/` (public) | `{fare_id, passengers:[{extra_kg, extra_pieces}], payment_method?}` -> itemised total with certainty flags |
| `POST /bookings/` | `{fare_id, passengers:[{passenger_id, extra_kg, extra_pieces}], payment_method:"CARD", contact_email?}`; optional `Idempotency-Key` header makes retries safe. Holds seats for 30 minutes |
| `GET /bookings/`, `GET /bookings/{id}/` | Own bookings (`?status=`). Includes price breakdown, passengers, payments, cancellation requests, history, `can_pay`, `can_cancel` |
| `POST /bookings/{id}/pay/` | `{method:"CARD", simulate?:"SUCCESS|DECLINED|ERROR"}`; **requires** an `Idempotency-Key` header. Simulated gateway only |
| `GET /bookings/{id}/ticket/` | Simulated e-ticket (confirmed bookings only) |
| `GET /bookings/{id}/cancellation-estimate/` | The refund calculation to show BEFORE confirming |
| `POST /bookings/{id}/cancel/` | `{reason?, expected_total_refund}`: must equal the estimate the passenger saw, else 409 |
| `GET /payments/{id}/receipt/` | Simulated receipt |
| `GET /me/transactions/`, `GET /me/refunds/` | Payment ledger (including failed attempts) and refund statuses |
| `GET /notifications/` (`?unread=1`), `POST /notifications/{id}/read/`, `POST /notifications/read-all/` | In-app notifications |
| `GET /airline/bookings/` (`?flight=`) | Airline staff: bookings on their own airline's flights (no birth dates or contact details) |
| `GET /admin/bookings/` (`?status=`, `?pnr=`) | Administrator: every booking |
| `POST /airline/flights/{id}/cancel/` | Now also processes affected bookings and returns `disruption: {bookings_disrupted, unpaid_bookings_cancelled}` |

Booking status lifecycle: `PENDING_PAYMENT -> CONFIRMED -> CANCELLED | COMPLETED`; `PENDING_PAYMENT <-> PAYMENT_FAILED`;
unpaid bookings can become `EXPIRED`; an airline-cancelled flight moves `CONFIRMED -> DISRUPTED -> CANCELLED` (full refund).

Refund model: `net = base fare - (airline penalty + platform fee) + unused taxes`, floored at 0. Service, payment and baggage
fees are not refunded on passenger cancellations; everything paid is refunded when the airline cancels. Penalty tiers and fees
are SIMULATED and configured in `TRAVIO_CANCELLATION_POLICY` / `TRAVIO_FEES` (settings).

## Not yet implemented
Travel documents and the readiness checker, flight-modification/rebooking requests (airline-cancelled passengers can only take a
refund for now), Smart Baggage Guarantee simulation, complaints, comparison endpoint, round-trip search, admin user
management and analytics, seat selection, child and infant fares, email delivery (notifications are in-app only).
