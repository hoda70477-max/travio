# TRAVIO React frontend

A responsive React + Vite frontend for the TRAVIO Django REST API.

## Included in this first frontend delivery

- Responsive landing page and flight search form.
- Flight results and flight details with fare selection.
- Transparent server-side price quote display.
- Passenger registration/sign-in using the backend's HttpOnly refresh-cookie + in-memory access-token flow.
- Saved traveller profiles.
- Booking creation, simulated payment, confirmation, and demo e-ticket views.
- Booking list, cancellation estimate/confirmation, and in-app notifications.
- Role-aware airline booking and administrator booking overview pages.

## Requirements

- Node.js 20.19+ or 22.12+ recommended.
- TRAVIO Django backend running at `http://127.0.0.1:8000`.

## Run on Windows PowerShell

From the `frontend` directory:

```powershell
npm install
npm run dev
```

Open `http://localhost:5173`.

Vite proxies `/api` to Django at `http://127.0.0.1:8000`. Keep the backend running in another terminal. If your backend runs elsewhere, edit `vite.config.js` or set `VITE_API_BASE` for a deployed setup.

## Important notes

- Flights, fares, payment, refunds, receipts, and tickets are simulated backend data. No real payment is made.
- The frontend does not collect or store card numbers.
- Authentication follows the backend API documentation: refresh token remains in an HttpOnly cookie; access token stays in memory only.
- Search uses the API's direct-flight endpoint. Round trips, seat maps, document readiness, complaints, and flight modifications are not exposed by the current backend API and are therefore not presented as working features.
- The airline/admin views reflect only endpoints currently present in the backend. They are monitoring views, not full CRUD management consoles.

## Build check

```powershell
npm run build
```
