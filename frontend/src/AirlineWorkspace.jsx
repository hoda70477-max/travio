import React, { useEffect, useState } from 'react'
import { api } from './api'
import './airline-workspace.css'

const cabins = ['ECONOMY', 'PREMIUM_ECONOMY', 'BUSINESS', 'FIRST']

function message(error) {
  return error?.message || 'Something went wrong. Please try again.'
}

function localToISO(value) {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : date.toISOString()
}

function localInput(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const offset = date.getTimezoneOffset() * 60000
  return new Date(date.getTime() - offset).toISOString().slice(0, 16)
}

function FlightForm({ onCreated, onCancel }) {
  const [form, setForm] = useState({
    flight_number: '',
    origin: '',
    destination: '',
    departure_at: '',
    arrival_at: '',
    aircraft_type: '',
    currency: 'USD',
    base_fare: '100',
    taxes: '25',
    seats_total: '100',
    cabin_bag_kg: '7',
    checked_pieces_included: '1',
    checked_kg_per_piece: '23',
    is_refundable: false
  })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const change = (key, value) => setForm(old => ({ ...old, [key]: value }))

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const departure = localToISO(form.departure_at)
      const arrival = localToISO(form.arrival_at)
      if (!departure || !arrival) throw new Error('Enter valid departure and arrival dates.')
      if (new Date(arrival) <= new Date(departure)) {
        throw new Error('Arrival must be after departure.')
      }

      await api.post('/airline/flights/', {
        flight_number: form.flight_number.trim().toUpperCase(),
        origin: form.origin.trim().toUpperCase(),
        destination: form.destination.trim().toUpperCase(),
        departure_at: departure,
        arrival_at: arrival,
        aircraft_type: form.aircraft_type,
        fares: [{
          cabin_class: 'ECONOMY',
          currency: form.currency.trim().toUpperCase(),
          base_fare: form.base_fare,
          taxes: form.taxes,
          seats_total: Number(form.seats_total),
          is_refundable: form.is_refundable,
          baggage: {
            cabin_bag_kg: Number(form.cabin_bag_kg),
            checked_pieces_included: Number(form.checked_pieces_included),
            checked_kg_per_piece: Number(form.checked_kg_per_piece),
            extra_kg_price: null,
            extra_piece_price: null,
            extra_price_certainty: 'CONFIRMED'
          }
        }]
      })
      onCreated()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="aw-form" onSubmit={submit}>
      <div className="aw-form-heading">
        <div>
          <span className="aw-eyebrow">NEW FLIGHT</span>
          <h3>Create a flight</h3>
        </div>
        <button type="button" className="aw-quiet" onClick={onCancel}>Close</button>
      </div>

      <div className="aw-fields">
        <label>Flight number
          <input required maxLength="8" value={form.flight_number}
            placeholder="Your airline code + number"
            onChange={e => change('flight_number', e.target.value)} />
        </label>
        <label>Origin IATA
          <input required maxLength="3" minLength="3" value={form.origin}
            placeholder="CAI" onChange={e => change('origin', e.target.value)} />
        </label>
        <label>Destination IATA
          <input required maxLength="3" minLength="3" value={form.destination}
            placeholder="DXB" onChange={e => change('destination', e.target.value)} />
        </label>
        <label>Departure date and time
          <input required type="datetime-local" value={form.departure_at}
            onChange={e => change('departure_at', e.target.value)} />
        </label>
        <label>Arrival date and time
          <input required type="datetime-local" value={form.arrival_at}
            onChange={e => change('arrival_at', e.target.value)} />
        </label>
        <label>Aircraft type
          <input maxLength="40" value={form.aircraft_type}
            placeholder="e.g. Airbus A320"
            onChange={e => change('aircraft_type', e.target.value)} />
        </label>
      </div>

      <div className="aw-subheading">Initial Economy fare</div>
      <div className="aw-fields">
        <label>Currency
          <input required maxLength="3" value={form.currency}
            onChange={e => change('currency', e.target.value)} />
        </label>
        <label>Base fare
          <input required type="number" min="0" step="0.01" value={form.base_fare}
            onChange={e => change('base_fare', e.target.value)} />
        </label>
        <label>Taxes
          <input required type="number" min="0" step="0.01" value={form.taxes}
            onChange={e => change('taxes', e.target.value)} />
        </label>
        <label>Total seats
          <input required type="number" min="1" max="1000" value={form.seats_total}
            onChange={e => change('seats_total', e.target.value)} />
        </label>
        <label>Cabin baggage (kg)
          <input required type="number" min="0" value={form.cabin_bag_kg}
            onChange={e => change('cabin_bag_kg', e.target.value)} />
        </label>
        <label>Included checked bags
          <input required type="number" min="0" value={form.checked_pieces_included}
            onChange={e => change('checked_pieces_included', e.target.value)} />
        </label>
        <label>Kg per checked bag
          <input required type="number" min="0" value={form.checked_kg_per_piece}
            onChange={e => change('checked_kg_per_piece', e.target.value)} />
        </label>
      </div>

      <label className="aw-check">
        <input type="checkbox" checked={form.is_refundable}
          onChange={e => change('is_refundable', e.target.checked)} />
        Refundable fare
      </label>

      {error && <p className="aw-error">{error}</p>}
      <button className="aw-primary" disabled={busy}>
        {busy ? 'Creating…' : 'Create flight'}
      </button>
      <p className="aw-hint">
        Times are entered in your browser's local time and converted to UTC.
        Airport-local times are shown in the flight details.
      </p>
    </form>
  )
}

function FlightCard({ flight, onRefresh }) {
  const [editing, setEditing] = useState(false)
  const [fareCabin, setFareCabin] = useState('ECONOMY')
  const [fare, setFare] = useState({
    currency: 'USD', base_fare: '100', taxes: '25',
    seats_total: '100', is_refundable: false,
    cabin_bag_kg: '7', checked_pieces_included: '1',
    checked_kg_per_piece: '23'
  })
  const [schedule, setSchedule] = useState({
    departure_at: localInput(flight.departure_at),
    arrival_at: localInput(flight.arrival_at),
    aircraft_type: flight.aircraft_type || ''
  })
  const [cancelReason, setCancelReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const scheduled = flight.status === 'SCHEDULED'

  async function saveSchedule(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const departure = localToISO(schedule.departure_at)
      const arrival = localToISO(schedule.arrival_at)
      if (!departure || !arrival || new Date(arrival) <= new Date(departure)) {
        throw new Error('Enter valid dates. Arrival must be after departure.')
      }
      await api.patch(`/airline/flights/${flight.id}/`, {
        departure_at: departure,
        arrival_at: arrival,
        aircraft_type: schedule.aircraft_type
      })
      setEditing(false)
      await onRefresh()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  async function saveFare(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.put(`/airline/flights/${flight.id}/fares/${fareCabin}/`, {
        currency: fare.currency.trim().toUpperCase(),
        base_fare: fare.base_fare,
        taxes: fare.taxes,
        seats_total: Number(fare.seats_total),
        is_refundable: fare.is_refundable,
        baggage: {
          cabin_bag_kg: Number(fare.cabin_bag_kg),
          checked_pieces_included: Number(fare.checked_pieces_included),
          checked_kg_per_piece: Number(fare.checked_kg_per_piece),
          extra_kg_price: null,
          extra_piece_price: null,
          extra_price_certainty: 'CONFIRMED'
        }
      })
      await onRefresh()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  async function cancelFlight() {
    if (!window.confirm(`Cancel flight ${flight.flight_number}? This may affect existing bookings.`)) return
    setBusy(true)
    setError('')
    try {
      await api.post(`/airline/flights/${flight.id}/cancel/`, { reason: cancelReason })
      await onRefresh()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className="aw-flight">
      <div className="aw-flight-top">
        <div>
          <span className="aw-eyebrow">{flight.airline?.name || 'AIRLINE FLIGHT'}</span>
          <h3>{flight.flight_number}</h3>
        </div>
        <span className={`aw-status ${scheduled ? 'is-scheduled' : 'is-other'}`}>
          {flight.status}
        </span>
      </div>

      <div className="aw-route">
        <div><strong>{flight.origin?.iata_code}</strong><span>{flight.origin?.city}</span></div>
        <div className="aw-route-line">────────→</div>
        <div><strong>{flight.destination?.iata_code}</strong><span>{flight.destination?.city}</span></div>
      </div>

      <div className="aw-flight-meta">
        <span>Departure: {flight.departure_local || flight.departure_at}</span>
        <span>Arrival: {flight.arrival_local || flight.arrival_at}</span>
        <span>{flight.aircraft_type || 'Aircraft not specified'}</span>
        <span>{flight.is_simulated ? 'Simulated flight' : 'Live data'}</span>
      </div>

      <div className="aw-fares">
        <strong>Published fares</strong>
        {flight.fares?.length ? flight.fares.map(item => (
          <div className="aw-fare-row" key={item.id || item.cabin_class}>
            <span>{item.cabin_class.replaceAll('_', ' ')}</span>
            <span>{item.currency} {item.price_preview?.confirmed_total ?? item.base_fare}</span>
            <span>{item.seats_available} seats available</span>
          </div>
        )) : <p className="aw-hint">No fares returned for this flight.</p>}
      </div>

      {scheduled && (
        <div className="aw-actions">
          <button type="button" className="aw-secondary" onClick={() => setEditing(v => !v)}>
            {editing ? 'Close editor' : 'Edit schedule'}
          </button>
        </div>
      )}

      {editing && scheduled && (
        <form className="aw-inline-form" onSubmit={saveSchedule}>
          <h4>Update schedule</h4>
          <label>Departure <input required type="datetime-local" value={schedule.departure_at}
            onChange={e => setSchedule(v => ({ ...v, departure_at: e.target.value }))} /></label>
          <label>Arrival <input required type="datetime-local" value={schedule.arrival_at}
            onChange={e => setSchedule(v => ({ ...v, arrival_at: e.target.value }))} /></label>
          <label>Aircraft <input maxLength="40" value={schedule.aircraft_type}
            onChange={e => setSchedule(v => ({ ...v, aircraft_type: e.target.value }))} /></label>
          <button className="aw-primary" disabled={busy}>Save schedule</button>
        </form>
      )}

      {scheduled && (
        <form className="aw-inline-form" onSubmit={saveFare}>
          <h4>Add or update a cabin fare</h4>
          <div className="aw-fields">
            <label>Cabin
              <select value={fareCabin} onChange={e => setFareCabin(e.target.value)}>
                {cabins.map(c => <option key={c} value={c}>{c.replaceAll('_', ' ')}</option>)}
              </select>
            </label>
            <label>Currency <input required maxLength="3" value={fare.currency}
              onChange={e => setFare(v => ({ ...v, currency: e.target.value }))} /></label>
            <label>Base fare <input required type="number" min="0" step="0.01" value={fare.base_fare}
              onChange={e => setFare(v => ({ ...v, base_fare: e.target.value }))} /></label>
            <label>Taxes <input required type="number" min="0" step="0.01" value={fare.taxes}
              onChange={e => setFare(v => ({ ...v, taxes: e.target.value }))} /></label>
            <label>Total seats <input required type="number" min="1" max="1000" value={fare.seats_total}
              onChange={e => setFare(v => ({ ...v, seats_total: e.target.value }))} /></label>
            <label>Cabin bag kg <input required type="number" min="0" value={fare.cabin_bag_kg}
              onChange={e => setFare(v => ({ ...v, cabin_bag_kg: e.target.value }))} /></label>
            <label>Checked bags <input required type="number" min="0" value={fare.checked_pieces_included}
              onChange={e => setFare(v => ({ ...v, checked_pieces_included: e.target.value }))} /></label>
            <label>Kg per bag <input required type="number" min="0" value={fare.checked_kg_per_piece}
              onChange={e => setFare(v => ({ ...v, checked_kg_per_piece: e.target.value }))} /></label>
          </div>
          <label className="aw-check">
            <input type="checkbox" checked={fare.is_refundable}
              onChange={e => setFare(v => ({ ...v, is_refundable: e.target.checked }))} />
            Refundable fare
          </label>
          <button className="aw-primary" disabled={busy}>Save fare</button>
        </form>
      )}

      {scheduled && (
        <div className="aw-cancel">
          <label>Cancellation reason
            <input value={cancelReason} maxLength="255"
              onChange={e => setCancelReason(e.target.value)}
              placeholder="Optional reason for passengers" />
          </label>
          <button type="button" className="aw-danger" disabled={busy} onClick={cancelFlight}>
            Cancel flight
          </button>
        </div>
      )}

      {error && <p className="aw-error">{error}</p>}
    </article>
  )
}

export default function AirlineWorkspace() {
  const [flights, setFlights] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showCreate, setShowCreate] = useState(false)

  async function loadFlights() {
    setError('')
    try {
      const data = await api.get('/airline/flights/')
      setFlights(Array.isArray(data) ? data : (data.results || []))
    } catch (e) {
      setError(message(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadFlights() }, [])

  return (
    <section className="aw-workspace">
      <div className="aw-heading">
        <div>
          <span className="aw-eyebrow">FLIGHT MANAGEMENT</span>
          <h2>Manage your flights</h2>
          <p>Create schedules, maintain fares, and manage flight status.</p>
        </div>
        <button className="aw-primary" onClick={() => setShowCreate(v => !v)}>
          {showCreate ? 'Close form' : '+ Create flight'}
        </button>
      </div>

      {showCreate && (
        <FlightForm onCancel={() => setShowCreate(false)}
          onCreated={async () => { setShowCreate(false); await loadFlights() }} />
      )}

      {error && <p className="aw-error">{error}</p>}
      {loading ? <p className="aw-hint">Loading airline flights…</p> :
        flights.length ? flights.map(f => (
          <FlightCard key={f.id} flight={f} onRefresh={loadFlights} />
        )) : (
          <div className="aw-empty">
            <strong>No flights found</strong>
            <p>Use Create flight to publish your first flight.</p>
          </div>
        )}
    </section>
  )
}