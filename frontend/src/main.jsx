
import React, { useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Plane, Search, CalendarDays, Users, ArrowRight, ArrowLeft, ArrowLeftRight,
  ShieldCheck, Luggage, Clock3, MapPin, UserRound, LogOut, Bell, Ticket,
  Wallet, LayoutDashboard, ChevronRight, CheckCircle2, AlertCircle, Menu, X,
  Plus, CreditCard, RefreshCw, Armchair
} from 'lucide-react'
import { api, initCsrf, refresh, login, register, logout, setAccess } from './api'
import AirlineWorkspace from './AirlineWorkspace'
import AdminAirlines from './AdminAirlines'
import './style.css'

const money = (v, c = 'USD') =>
  new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: c,
    maximumFractionDigits: 2
  }).format(Number(v || 0))

const date = (v, opts = {}) =>
  v
    ? new Intl.DateTimeFormat('en-US', {
        dateStyle: 'medium',
        timeStyle: 'short',
        ...opts
      }).format(new Date(v))
    : 'ط£آ¢أ¢â€ڑآ¬أ¢â‚¬â€Œ'

const errText = e => e?.message || 'Something went wrong. Please try again.'

function App() {
  const [user, setUser] = useState(null)
  const [page, setPage] = useState('home')
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState('')
  const [mobile, setMobile] = useState(false)

  const [search, setSearch] = useState({
    origin: 'CAI',
    destination: 'DXB',
    date: new Date(Date.now() + 86400000 * 7).toISOString().slice(0, 10),
    passengers: 1,
    cabin: 'ECONOMY',
    sort: 'price'
  })

  const [results, setResults] = useState([])
  const [selected, setSelected] = useState(null)
  const [booking, setBooking] = useState(null)
  const [availableSeats, setAvailableSeats] = useState([])
  const [selectedSeatIds, setSelectedSeatIds] = useState({})
  const [activeSeatPassengerId, setActiveSeatPassengerId] = useState('')
  const [seatLoading, setSeatLoading] = useState(false)
  const [bookings, setBookings] = useState([])
  const [travellers, setTravellers] = useState([])
  const [documents, setDocuments] = useState([])
  const [readinessResults, setReadinessResults] = useState({})
  const [readinessLoading, setReadinessLoading] = useState({})
  const [readinessBookings, setReadinessBookings] = useState({})
  const [notifications, setNotifications] = useState([])

  const [authMode, setAuthMode] = useState('login')
  const [authForm, setAuthForm] = useState({
    email: '',
    password: '',
    first_name: '',
    last_name: ''
  })
  const [busy, setBusy] = useState(false)

  const [travellerForm, setTravellerForm] = useState({
    first_name: '',
    last_name: '',
    date_of_birth: '',
    nationality: 'EG'
  })

  const [documentForm, setDocumentForm] = useState({
    passenger: '',
    document_type: 'PASSPORT',
    issuing_country: 'EG',
    expiry_date: ''
  })
  const [editingDocument, setEditingDocument] = useState(null)

  const [extraKg, setExtraKg] = useState(0)
  const [extraPieces, setExtraPieces] = useState(0)
  const [quote, setQuote] = useState(null)
  const [cancelEstimate, setCancelEstimate] = useState(null)

  const [airlineBookings, setAirlineBookings] = useState([])
  const [adminBookings, setAdminBookings] = useState([])

  const flash = m => {
    setNotice(m)
    window.clearTimeout(flash.timer)
    flash.timer = window.setTimeout(() => setNotice(''), 5000)
  }

  useEffect(() => {
    ;(async () => {
      try {
        await initCsrf()
        const r = await refresh()
        setUser(r.user)
      } catch {
      } finally {
        setLoading(false)
      }
    })()
  }, [])

  useEffect(() => {
    if (user) {
      loadBookings()
      loadTravellers()
      loadTravelDocuments()
      loadNotifications()
    }
  }, [user])

  async function loadBookings() {
    try {
      setBookings((await api.get('/bookings/')).results || [])
    } catch (e) {
      flash(errText(e))
    }
  }

  async function loadTravellers() {
    try {
      setTravellers((await api.get('/passengers/')).results || [])
    } catch {}
  }

  async function loadTravelDocuments() {
    if (user?.role !== 'PASSENGER') return

    try {
      setDocuments((await api.get('/travel-documents/')).results || [])
    } catch (e) {
      flash(errText(e))
    }
  }

  async function checkTravelReadiness(bookingId, passengerId) {
    const key = `${bookingId}:${passengerId}`

    setReadinessLoading(prev => ({ ...prev, [key]: true }))

    try {
      const result = await api.post('/travel-documents/readiness-check/', {
        booking_id: bookingId,
        booking_passenger_id: passengerId
      })

      setReadinessResults(prev => ({ ...prev, [key]: result }))
    } catch (e) {
      flash(errText(e))
    } finally {
      setReadinessLoading(prev => ({ ...prev, [key]: false }))
    }
  }

  async function loadReadinessBooking(bookingId) {
    try {
      const detail = await api.get(`/bookings/${bookingId}/`)
      setReadinessBookings(prev => ({ ...prev, [bookingId]: detail }))
    } catch (e) {
      flash(errText(e))
    }
  }

  async function loadNotifications() {
    try {
      setNotifications((await api.get('/notifications/?unread=1')).results || [])
    } catch {}
  }

  async function doAuth(e) {
    e.preventDefault()
    setBusy(true)

    try {
      const u =
        authMode === 'login'
          ? await login(authForm.email, authForm.password)
          : await register(authForm)

      setUser(u)
      setPage('home')
      flash(authMode === 'login' ? 'Welcome back.' : 'Your TRAVIO account is ready.')
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  async function doSearch(e) {
    e?.preventDefault()
    setBusy(true)
    setSelected(null)
    setPage('search')

    try {
      const q = new URLSearchParams({
        ...search,
        passengers: String(search.passengers)
      })

      const data = await api.get(`/flights/search/?${q}`)
      setResults(data.results || [])

      if (!data.results?.length) {
        flash('No flights found for this route and date. Try another date.')
      }
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  async function openFlight(row) {
    setBusy(true)

    try {
      const d = await api.get(`/flights/${row.flight.id}/`)

      const selectedFare =
        d.fares?.find(f => f.id === row.fare?.id) ||
        d.fares?.find(f => f.cabin_class === search.cabin) ||
        d.fares?.[0] ||
        null

      setSelected({
        ...row,
        detail: d,
        fare: selectedFare
      })

      setQuote(null)
      setExtraKg(0)
      setExtraPieces(0)
      setPage('flight')
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  

  async function saveTraveller(e) {
    e.preventDefault()
    setBusy(true)

    try {
      await api.post('/passengers/', travellerForm)

      setTravellerForm({
        first_name: '',
        last_name: '',
        date_of_birth: '',
        nationality: 'EG'
      })

      await loadTravellers()
      flash('Traveller saved.')
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  async function saveTravelDocument(e) {
    e.preventDefault()

    if (!documentForm.passenger) {
      flash('Please select a traveller first.')
      return
    }

    setBusy(true)

    try {
      const payload = {
        ...documentForm,
        issuing_country: documentForm.issuing_country.toUpperCase()
      }

      if (editingDocument) {
        await api.patch(
          `/travel-documents/${editingDocument}/`,
          payload
        )
        flash('Travel document updated.')
      } else {
        await api.post('/travel-documents/', payload)
        flash('Travel document saved.')
      }

      setEditingDocument(null)
      setDocumentForm({
        passenger: travellers[0]?.id || '',
        document_type: 'PASSPORT',
        issuing_country: 'EG',
        expiry_date: ''
      })

      await loadTravelDocuments()
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  function editTravelDocument(doc) {
    setEditingDocument(doc.id)
    setDocumentForm({
      passenger: doc.passenger,
      document_type: doc.document_type,
      issuing_country: doc.issuing_country,
      expiry_date: doc.expiry_date
    })
  }

  async function deleteTravelDocument(id) {
    if (!window.confirm('Delete this travel document?')) return

    setBusy(true)

    try {
      await api.del(`/travel-documents/${id}/`)
      if (editingDocument === id) {
        setEditingDocument(null)
      }
      await loadTravelDocuments()
      flash('Travel document deleted.')
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  async function getQuote() {
    if (!selected?.fare?.id) return

    try {
      const q = await api.post('/pricing/quote/', {
        fare_id: selected.fare.id,
        passengers: Array.from(
          { length: Number(search.passengers) },
          () => ({
            extra_kg: Number(extraKg),
            extra_pieces: Number(extraPieces)
          })
        ),
        payment_method: 'CARD'
      })

      setQuote(q)
    } catch (e) {
      flash(errText(e))
    }
  }

  async function loadSeatOptions(bookingId, fallbackBooking = null) {
    if (fallbackBooking) setBooking(fallbackBooking)
    setSeatLoading(true)

    try {
      const [detail, inventory] = await Promise.all([
        api.get(`/bookings/${bookingId}/`),
        api.get(`/bookings/${bookingId}/available-seats/`)
      ])

      const currentBooking = detail || fallbackBooking
      setBooking(currentBooking)
      setAvailableSeats(inventory.seats || [])

      const initialSelections = {}
      for (const passenger of currentBooking.passengers || []) {
        const seatId = passenger.seat_assignment?.flight_seat_id
        if (seatId) initialSelections[passenger.id] = seatId
      }

      setSelectedSeatIds(initialSelections)
      setActiveSeatPassengerId(
        currentBooking.passengers?.[0]?.id || ''
      )
    } catch (e) {
      setAvailableSeats([])
      flash(`Could not load seat map: ${errText(e)}`)
    } finally {
      setSeatLoading(false)
    }
  }

  async function saveSeatSelection() {
    if (!booking) return

    const passengers = booking.passengers || []
    const assignments = passengers
      .map(passenger => ({
        booking_passenger_id: passenger.id,
        flight_seat_id: selectedSeatIds[passenger.id]
      }))
      .filter(item => item.flight_seat_id)

    if (!passengers.length || assignments.length !== passengers.length) {
      flash('Choose one seat for every traveller before saving.')
      return
    }

    setBusy(true)
    try {
      await api.post(`/bookings/${booking.id}/select-seats/`, {
        assignments
      })

      const updated = await api.get(`/bookings/${booking.id}/`)
      setBooking(updated)
      flash('Seat selection saved successfully.')
      await loadBookings()
    } catch (e) {
      flash(errText(e))
      await loadSeatOptions(booking.id, booking)
    } finally {
      setBusy(false)
    }
  }
  async function createBooking() {
    if (!user) {
      setPage('auth')
      setAuthMode('login')
      flash('Sign in to continue with your booking.')
      return
    }

    if (!travellers.length) {
      setPage('travellers')
      flash('Add at least one traveller before booking.')
      return
    }

    setBusy(true)

    try {
      const selectedPeople = travellers.slice(0, Number(search.passengers))

      if (selectedPeople.length < Number(search.passengers)) {
        flash(`Please save ${search.passengers} traveller profile(s) first.`)
        setPage('travellers')
        return
      }

      const b = await api.post(
        '/bookings/',
        {
          fare_id: selected.fare.id,
          passengers: selectedPeople.map(p => ({
            passenger_id: p.id,
            extra_kg: Number(extraKg),
            extra_pieces: Number(extraPieces)
          })),
          payment_method: 'CARD',
          contact_email: user.email
        },
        { 'Idempotency-Key': crypto.randomUUID() }
      )

      await loadSeatOptions(b.id, b)
      setPage('checkout')
      await loadBookings()
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  async function payNow() {
    if (!booking) return
    setBusy(true)

    try {
      await api.post(
        `/bookings/${booking.id}/pay/`,
        { method: 'CARD', simulate: 'SUCCESS' },
        { 'Idempotency-Key': crypto.randomUUID() }
      )

      const b = await api.get(`/bookings/${booking.id}/`)
      setBooking(b)
      await loadBookings()
      setPage('confirmation')
      flash('Payment simulation succeeded. Your demo ticket is ready.')
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  async function showCancel(b) {
    setBooking(b)

    try {
      setCancelEstimate(
        await api.get(`/bookings/${b.id}/cancellation-estimate/`)
      )
      setPage('cancel')
    } catch (e) {
      flash(errText(e))
    }
  }

  async function cancelBooking() {
    setBusy(true)

    try {
      const b = await api.post(
        `/bookings/${booking.id}/cancel/`,
        {
          reason: 'Passenger requested cancellation',
          expected_total_refund: cancelEstimate?.total_refund || '0.00'
        }
      )

      setBooking(b)
      await loadBookings()
      setPage('bookings')
      flash('Cancellation request processed.')
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  async function roleDashboard() {
    setBusy(true)

    try {
      if (user?.role === 'AIRLINE_STAFF') {
        const d = await api.get('/airline/bookings/')
        setAirlineBookings(d.results || [])
        setPage('staff')
      } else if (user?.role === 'ADMIN') {
        const d = await api.get('/admin/bookings/')
        setAdminBookings(d.results || [])
        setPage('admin')
      } else {
        setPage('bookings')
      }
    } catch (e) {
      flash(errText(e))
    } finally {
      setBusy(false)
    }
  }

  function go(p) {
    setPage(p)
    setMobile(false)
  }

  if (loading) {
    return (
      <div className="loading">
        <div className="brand-mark"><Plane /></div>
        <span>Preparing your journeyط£آ¢أ¢â€ڑآ¬ط¢آ¦</span>
      </div>
    )
  }

  const isStaff = user?.role === 'AIRLINE_STAFF'
  const isAdmin = user?.role === 'ADMIN'

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="brand" onClick={() => go('home')}>
          <span className="brand-mark"><Plane size={19} /></span>
          <span>TRAVIO<small>TRAVEL WITH CLARITY</small></span>
        </button>

        <button className="mobile-menu" onClick={() => setMobile(!mobile)}>
          {mobile ? <X /> : <Menu />}
        </button>

        <nav className={mobile ? 'nav open' : 'nav'}>
          <button onClick={() => go('home')} className={page === 'home' ? 'active' : ''}>
            Explore
          </button>

          {user && (
            <>
              <button onClick={() => go('bookings')}>My bookings</button>
              <button onClick={() => go('travellers')}>Travellers</button>
              {user.role === 'PASSENGER' && (
                <button onClick={() => go('documents')}>Travel Documents</button>
              )}
              <button onClick={() => go('notifications')}>
                Notifications {notifications.length > 0 && <i>{notifications.length}</i>}
              </button>
              {(isStaff || isAdmin) && (
                <button onClick={roleDashboard}>Workspace</button>
              )}
            </>
          )}
        </nav>

        <div className="top-actions">
          {user ? (
            <>
              <span className="user-chip">
                <span className="avatar">{user.first_name?.[0] || 'T'}</span>
                <span>{user.first_name}</span>
              </span>

              <button
                className="icon-btn"
                title="Sign out"
                onClick={async () => {
                  await logout()
                  setUser(null)
                  setPage('home')
                  flash('You have signed out.')
                }}
              >
                <LogOut size={17} />
              </button>
            </>
          ) : (
            <button
              className="btn btn-dark btn-small"
              onClick={() => {
                setAuthMode('login')
                go('auth')
              }}
            >
              Sign in <ArrowRight size={15} />
            </button>
          )}
        </div>
      </header>

      {notice && (
        <div className="toast" role="status">
          <AlertCircle size={17} />
          <span>{notice}</span>
          <button onClick={() => setNotice('')}><X size={15} /></button>
        </div>
      )}

      <main>
        {page === 'home' && (
          <>
            <section className="hero">
              <div className="hero-copy">
                <div className="eyebrow"><span /> SMARTER FLIGHT BOOKING</div>
                <h1>Your next journey<br /><em>starts here.</em></h1>
                <p>
                  Find the right flight with clear pricing, thoughtful details,
                  and a smoother way to travel.
                </p>
                <div className="hero-points">
                  <span><ShieldCheck size={16} /> Transparent pricing</span>
                  <span><Luggage size={16} /> Baggage clarity</span>
                </div>
              </div>

              <div className="hero-art">
                <div className="orbit orbit-one" />
                <div className="orbit orbit-two" />
                <div className="plane-illustration">
                  <Plane size={110} strokeWidth={1.1} />
                </div>
                <div className="floating-card">
                  <span className="mini-label">YOUR JOURNEY</span>
                  <strong>Made simple.</strong>
                  <span className="route-line"><b>CAI</b><i /><b>DXB</b></span>
                </div>
                <div className="hero-stamp">ط£آ¢ط¥â€œط¢آ¦<br />GO<br />FAR</div>
              </div>
            </section>

            <section className="search-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">PLAN YOUR TRIP</span>
                  <h2>Where would you like to go?</h2>
                </div>
                <span className="one-way">ONE WAY <span>ط·آ¢ط¢آ·</span> DIRECT FLIGHTS</span>
              </div>

              <form className="search-form" onSubmit={doSearch}>
                <label className="field">
                  <span>FROM</span>
                  <div>
                    <MapPin size={17} />
                    <input
                      value={search.origin}
                      onChange={e => setSearch({ ...search, origin: e.target.value.toUpperCase() })}
                      maxLength="3"
                      required
                      placeholder="Airport code"
                    />
                  </div>
                </label>

                <button
                  type="button"
                  className="swap-btn"
                  onClick={() => setSearch({
                    ...search,
                    origin: search.destination,
                    destination: search.origin
                  })}
                >
                  <ArrowLeftRight size={17} />
                </button>

                <label className="field">
                  <span>TO</span>
                  <div>
                    <MapPin size={17} />
                    <input
                      value={search.destination}
                      onChange={e => setSearch({ ...search, destination: e.target.value.toUpperCase() })}
                      maxLength="3"
                      required
                      placeholder="Airport code"
                    />
                  </div>
                </label>

                <label className="field">
                  <span>DEPARTURE</span>
                  <div>
                    <CalendarDays size={17} />
                    <input
                      type="date"
                      min={new Date().toISOString().slice(0, 10)}
                      value={search.date}
                      onChange={e => setSearch({ ...search, date: e.target.value })}
                      required
                    />
                  </div>
                </label>

                <label className="field">
                  <span>TRAVELLERS</span>
                  <div>
                    <Users size={17} />
                    <select
                      value={search.passengers}
                      onChange={e => setSearch({ ...search, passengers: Number(e.target.value) })}
                    >
                      {[1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => (
                        <option key={n} value={n}>
                          {n} {n === 1 ? 'Passenger' : 'Passengers'}
                        </option>
                      ))}
                    </select>
                  </div>
                </label>

                <label className="field">
                  <span>CLASS</span>
                  <div>
                    <Ticket size={17} />
                    <select
                      value={search.cabin}
                      onChange={e => setSearch({ ...search, cabin: e.target.value })}
                    >
                      <option value="ECONOMY">Economy</option>
                      <option value="PREMIUM_ECONOMY">Premium economy</option>
                      <option value="BUSINESS">Business</option>
                      <option value="FIRST">First</option>
                    </select>
                  </div>
                </label>

                <button className="btn btn-primary search-submit" disabled={busy}>
                  {busy ? <RefreshCw className="spin" /> : <Search size={18} />}
                  Find flights
                </button>
              </form>
            </section>

            <section className="trust-row">
              <div><ShieldCheck /><span><b>Know the full price</b><small>See fees before you book</small></span></div>
              <div><Clock3 /><span><b>Less uncertainty</b><small>Clear fare and baggage details</small></span></div>
              <div><Ticket /><span><b>All in one place</b><small>Your bookings and tickets</small></span></div>
            </section>

            <section className="below-fold">
              <div>
                <span className="eyebrow">A BETTER WAY TO FLY</span>
                <h2>Every detail, <em>thought through.</em></h2>
              </div>

              <div className="feature-grid">
                <article>
                  <span className="feature-icon"><Wallet /></span>
                  <h3>True-cost pricing</h3>
                  <p>Understand the fare, taxes, service fees, and extras before making a decision.</p>
                </article>
                <article>
                  <span className="feature-icon"><Luggage /></span>
                  <h3>Baggage, made clear</h3>
                  <p>Compare what is included and what additional baggage may cost.</p>
                </article>
                <article>
                  <span className="feature-icon"><ShieldCheck /></span>
                  <h3>Booking confidence</h3>
                  <p>Keep your booking details, payment status, and demo ticket together.</p>
                </article>
              </div>
            </section>
          </>
        )}

        {page === 'auth' && (
          <section className="auth-layout">
            <div className="auth-side">
              <span className="eyebrow">WELCOME ABOARD</span>
              <h1>Travel begins<br /><em>with TRAVIO.</em></h1>
              <p>Sign in to manage your journeys, save travellers, and keep every detail close.</p>
            </div>

            <form className="auth-card" onSubmit={doAuth}>
              <span className="eyebrow">YOUR ACCOUNT</span>
              <h2>{authMode === 'login' ? 'Welcome back' : 'Create your account'}</h2>
              <p>{authMode === 'login' ? 'Sign in to continue your journey.' : 'Join TRAVIO and plan your next trip.'}</p>

              {authMode === 'register' && (
                <div className="two-fields">
                  <label>
                    First name
                    <input
                      required
                      value={authForm.first_name}
                      onChange={e => setAuthForm({ ...authForm, first_name: e.target.value })}
                    />
                  </label>
                  <label>
                    Last name
                    <input
                      required
                      value={authForm.last_name}
                      onChange={e => setAuthForm({ ...authForm, last_name: e.target.value })}
                    />
                  </label>
                </div>
              )}

              <label>
                Email address
                <input
                  type="email"
                  required
                  value={authForm.email}
                  onChange={e => setAuthForm({ ...authForm, email: e.target.value })}
                />
              </label>

              <label>
                Password
                <input
                  type="password"
                  required
                  minLength="8"
                  value={authForm.password}
                  onChange={e => setAuthForm({ ...authForm, password: e.target.value })}
                />
              </label>

              <button className="btn btn-primary full" disabled={busy}>
                {busy ? 'Please waitط£آ¢أ¢â€ڑآ¬ط¢آ¦' : authMode === 'login' ? 'Sign in' : 'Create account'}
                <ArrowRight size={17} />
              </button>

              <div className="auth-switch">
                {authMode === 'login' ? 'New to TRAVIO?' : 'Already have an account?'}
                {' '}
                <button
                  type="button"
                  onClick={() => setAuthMode(authMode === 'login' ? 'register' : 'login')}
                >
                  {authMode === 'login' ? 'Create an account' : 'Sign in'}
                </button>
              </div>
            </form>
          </section>
        )}

        {page === 'search' && (
          <section className="content-page">
            <PageTitle
              eyebrow="FLIGHT RESULTS"
              title="Choose your journey"
              subtitle={`${search.origin} ط£آ¢أ¢â‚¬آ أ¢â‚¬â„¢ ${search.destination} ط·آ¢ط¢آ· ${search.date} ط·آ¢ط¢آ· ${search.passengers} passenger(s)`}
            />

            <div className="results-toolbar">
              <span>{results.length} flight option(s)</span>
              <label>
                Sort by
                <select
                  value={search.sort}
                  onChange={e => {
                    setSearch({ ...search, sort: e.target.value })
                    doSearch()
                  }}
                >
                  <option value="price">Lowest price</option>
                  <option value="duration">Duration</option>
                  <option value="departure">Departure</option>
                  <option value="arrival">Arrival</option>
                </select>
              </label>
            </div>

            {results.map((r, i) => (
              <FlightCard
                key={r.flight.id + i}
                row={r}
                onChoose={() => openFlight(r)}
              />
            ))}

            {!results.length && (
              <Empty
                icon={<Plane />}
                title="No flights to show"
                text="Try changing your route or departure date."
                action={() => go('home')}
                actionText="Edit search"
              />
            )}
          </section>
        )}

        {page === 'flight' && selected && (
          <section className="content-page">
            <button className="back-link" onClick={() => go('search')}>
              <ArrowLeft size={16} /> Back to results
            </button>

            <PageTitle
              eyebrow="FLIGHT DETAILS"
              title="Your flight, your choice"
              subtitle="Review the journey and choose the fare that works for you."
            />

            <FlightCard row={selected} detailed />

            <div className="booking-layout">
              <div className="white-card">
                <h3>Choose your fare</h3>

                <div className="fare-list">
                  {(selected.detail?.fares || []).map(f => (
                    <button
                      key={f.id}
                      className={`fare-option ${selected.fare?.id === f.id ? 'chosen' : ''}`}
                      onClick={() => {
                        setSelected({ ...selected, fare: f })
                        setQuote(null)
                      }}
                    >
                      <span>
                        <b>{f.cabin_class.replaceAll('_', ' ')}</b>
                        <small>
                          {f.seats_available} seats available ط·آ¢ط¢آ·
                          {' '}
                          {f.is_refundable ? 'Refundable' : 'Non-refundable'}
                        </small>
                      </span>

                      <strong>
                        {money(
                          f.price_preview?.total || Number(f.base_fare) + Number(f.taxes),
                          f.currency
                        )}
                      </strong>

                      <span className="radio-dot" />
                    </button>
                  ))}
                </div>

                <div className="extras">
                  <h3>Optional baggage extras</h3>

                  <div className="two-fields">
                    <label>
                      Extra checked baggage (kg)
                      <input
                        type="number"
                        min="0"
                        max="100"
                        value={extraKg}
                        onChange={e => {
                          setExtraKg(e.target.value)
                          setQuote(null)
                        }}
                      />
                    </label>

                    <label>
                      Extra baggage pieces
                      <input
                        type="number"
                        min="0"
                        max="5"
                        value={extraPieces}
                        onChange={e => {
                          setExtraPieces(e.target.value)
                          setQuote(null)
                        }}
                      />
                    </label>
                  </div>

                  <button className="btn btn-outline" onClick={getQuote}>
                    Calculate transparent total <ArrowRight size={16} />
                  </button>

                  {quote && (
                    <div className="quote-box">
                      <div className="quote-top">
                        <b>Estimated total</b>
                        <strong>{money(quote.total, quote.currency)}</strong>
                      </div>

                      {(quote.lines || []).map((l, i) => (
                        <div className="quote-line" key={i}>
                          <span>
                            {l.description || l.label || l.name || 'Price item'}
                            {' '}
                            <small>{l.certainty || ''}</small>
                          </span>
                          <b>{l.amount ? money(l.amount, quote.currency) : 'ط£آ¢أ¢â€ڑآ¬أ¢â‚¬â€Œ'}</b>
                        </div>
                      ))}

                      <p>Prices are calculated by TRAVIO's demo pricing engine.</p>
                    </div>
                  )}
                </div>
              </div>

              <aside className="white-card summary-card">
                <span className="eyebrow">YOUR SELECTION</span>
                <h3>Ready to book?</h3>
                <p>Save traveller details and continue to a secure demo checkout.</p>

                <div className="summary-total">
                  <small>Starting from</small>
                  <strong>
                    {money(
                      selected.fare?.price_preview?.total ||
                      selected.price_quote?.total ||
                      Number(selected.fare?.base_fare || 0) +
                      Number(selected.fare?.taxes || 0),
                      selected.fare?.currency
                    )}
                  </strong>
                </div>

                <button
                  className="btn btn-primary full"
                  disabled={!selected.fare || busy}
                  onClick={createBooking}
                >
                  Continue to booking <ArrowRight size={17} />
                </button>

                <small className="muted-note">Payment is simulated. No real charge is made.</small>
              </aside>
            </div>
          </section>
        )}

        {page === 'travellers' && (
          <section className="content-page">
            <PageTitle
              eyebrow="TRAVEL PROFILES"
              title="Your travellers"
              subtitle="Save passenger details exactly as they appear on travel documents."
            />

            <div className="booking-layout">
              <form className="white-card form-card" onSubmit={saveTraveller}>
                <h3>Add a traveller</h3>

                <div className="two-fields">
                  <label>
                    First name
                    <input
                      required
                      value={travellerForm.first_name}
                      onChange={e => setTravellerForm({ ...travellerForm, first_name: e.target.value })}
                    />
                  </label>
                  <label>
                    Last name
                    <input
                      required
                      value={travellerForm.last_name}
                      onChange={e => setTravellerForm({ ...travellerForm, last_name: e.target.value })}
                    />
                  </label>
                </div>

                <label>
                  Date of birth
                  <input
                    type="date"
                    required
                    value={travellerForm.date_of_birth}
                    onChange={e => setTravellerForm({ ...travellerForm, date_of_birth: e.target.value })}
                  />
                </label>

                <label>
                  Nationality (2-letter code)
                  <input
                    required
                    maxLength="2"
                    value={travellerForm.nationality}
                    onChange={e => setTravellerForm({ ...travellerForm, nationality: e.target.value.toUpperCase() })}
                  />
                </label>

                <button className="btn btn-primary" disabled={busy}>
                  <Plus size={17} /> Save traveller
                </button>
              </form>

              <div className="white-card">
                <h3>Saved profiles <span className="count-pill">{travellers.length}</span></h3>

                {travellers.map(t => (
                  <div className="traveller-row" key={t.id}>
                    <span className="avatar pale"><UserRound /></span>
                    <span>
                      <b>{t.first_name} {t.last_name}</b>
                      <small>{t.nationality} ط·آ¢ط¢آ· Born {t.date_of_birth}</small>
                    </span>
                    <CheckCircle2 className="success-icon" />
                  </div>
                ))}

                {!travellers.length && (
                  <Empty
                    icon={<Users />}
                    title="No travellers saved"
                    text="Add your details to make booking quicker."
                  />
                )}
              </div>
            </div>
          </section>
        )}

        {page === 'documents' && (
          <section className="content-page">
            <PageTitle
              eyebrow="TRAVEL DOCUMENTS"
              title="My travel documents"
              subtitle="Keep track of your travel document details in one place."
            />

            <div className="notice-box">
              <ShieldCheck size={18} />
              <span>
                Demo mode: save document metadata only. Do not enter real
                passport numbers or upload real document images. Verification
                and travel requirements are not official.
              </span>
            </div>

            <div className="booking-layout">
              <form
                className="white-card form-card"
                onSubmit={saveTravelDocument}
              >
                <h3>
                  {editingDocument ? 'Edit document' : 'Add a document'}
                </h3>

                <label>
                  Traveller
                  <select
                    required
                    value={documentForm.passenger}
                    onChange={e => setDocumentForm({
                      ...documentForm,
                      passenger: e.target.value
                    })}
                    style={{
                      width: '100%',
                      height: 43,
                      border: '1px solid #dfe6ef',
                      borderRadius: 8,
                      padding: '0 11px',
                      marginTop: 7,
                      background: '#fff'
                    }}
                  >
                    <option value="">Select a traveller</option>
                    {travellers.map(t => (
                      <option key={t.id} value={t.id}>
                        {t.first_name} {t.last_name}
                      </option>
                    ))}
                  </select>
                </label>

                <label>
                  Document type
                  <select
                    required
                    value={documentForm.document_type}
                    onChange={e => setDocumentForm({
                      ...documentForm,
                      document_type: e.target.value
                    })}
                    style={{
                      width: '100%',
                      height: 43,
                      border: '1px solid #dfe6ef',
                      borderRadius: 8,
                      padding: '0 11px',
                      marginTop: 7,
                      background: '#fff'
                    }}
                  >
                    <option value="PASSPORT">Passport</option>
                    <option value="VISA">Visa</option>
                    <option value="NATIONAL_ID">National ID</option>
                    <option value="RESIDENCE_PERMIT">Residence Permit</option>
                    <option value="VACCINATION_CERTIFICATE">
                      Vaccination Certificate
                    </option>
                  </select>
                </label>

                <label>
                  Issuing country (2-letter code)
                  <input
                    required
                    minLength="2"
                    maxLength="2"
                    pattern="[A-Za-z]{2}"
                    value={documentForm.issuing_country}
                    onChange={e => setDocumentForm({
                      ...documentForm,
                      issuing_country: e.target.value.toUpperCase()
                    })}
                  />
                </label>

                <label>
                  Expiry date
                  <input
                    required
                    type="date"
                    min={new Date().toISOString().slice(0, 10)}
                    value={documentForm.expiry_date}
                    onChange={e => setDocumentForm({
                      ...documentForm,
                      expiry_date: e.target.value
                    })}
                  />
                </label>

                <button
                  className="btn btn-primary"
                  disabled={busy || !travellers.length}
                >
                  <Plus size={17} />
                  {editingDocument ? 'Update document' : 'Save document'}
                </button>

                {editingDocument && (
                  <button
                    type="button"
                    className="btn btn-outline"
                    style={{ marginLeft: 8 }}
                    onClick={() => {
                      setEditingDocument(null)
                      setDocumentForm({
                        passenger: travellers[0]?.id || '',
                        document_type: 'PASSPORT',
                        issuing_country: 'EG',
                        expiry_date: ''
                      })
                    }}
                  >
                    Cancel edit
                  </button>
                )}

                {!travellers.length && (
                  <p className="muted-note">
                    Add a traveller profile before saving a document.
                  </p>
                )}
              </form>

              <div className="white-card">
                <h3>
                  Saved documents{' '}
                  <span className="count-pill">{documents.length}</span>
                </h3>

                {documents.map(doc => {
                  const person = travellers.find(
                    t => t.id === doc.passenger
                  )

                  return (
                    <div
                      key={doc.id}
                      style={{
                        padding: '16px 0',
                        borderTop: '1px solid var(--line)'
                      }}
                    >
                      <div style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        gap: 12,
                        alignItems: 'center'
                      }}>
                        <div>
                          <b style={{ fontSize: 13 }}>
                            {doc.document_type.replace(/_/g, ' ')}
                          </b>
                          <small style={{
                            display: 'block',
                            color: 'var(--muted)',
                            marginTop: 5
                          }}>
                            {person
                              ? `${person.first_name} ${person.last_name}`
                              : 'Traveller'}
                          </small>
                        </div>

                        <span className="count-pill">
                          {doc.verification_status}
                        </span>
                      </div>

                      <p style={{
                        fontSize: 11,
                        color: 'var(--muted)',
                        margin: '12px 0'
                      }}>
                        Issued by: {doc.issuing_country}
                        {' ط·آ¢ط¢آ· '}
                        Expires: {doc.expiry_date}
                      </p>

                      <div style={{
                        display: 'flex',
                        gap: 8,
                        flexWrap: 'wrap'
                      }}>
                        <button
                          type="button"
                          className="btn btn-outline btn-small"
                          disabled={busy}
                          onClick={() => editTravelDocument(doc)}
                        >
                          Edit
                        </button>

                        <button
                          type="button"
                          className="btn btn-danger btn-small"
                          disabled={busy}
                          onClick={() => deleteTravelDocument(doc.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  )
                })}

                {!documents.length && (
                  <Empty
                    icon={<ShieldCheck />}
                    title="No documents saved"
                    text="Add a document to keep its expiry details organized."
                  />
                )}
              </div>
            </div>
          </section>
        )}

        {page === 'checkout' && booking && (
          <section className="content-page narrow">
            <PageTitle
              eyebrow="CHECKOUT"
              title="Review and confirm"
              subtitle="Your seat is held for a limited time while payment is pending."
            />

            <div className="white-card checkout-card">
              <div className="checkout-status"><span className="status-dot" /> PENDING PAYMENT</div>
              <h2>Booking {booking.pnr}</h2>
              <p>
                {booking.flight?.origin?.city} ({booking.flight?.origin?.iata_code})
                {' ط£آ¢أ¢â‚¬آ أ¢â‚¬â„¢ '}
                {booking.flight?.destination?.city} ({booking.flight?.destination?.iata_code})
              </p>

              <div className="seat-picker">
                <div className="seat-picker-heading">
                  <div>
                    <h3><Armchair size={19} /> Choose your seats</h3>
                    <p>Seat selection is optional. Choose one seat for each traveller.</p>
                  </div>
                  <span className="seat-cabin-label">
                    {booking.cabin_class?.replaceAll('_', ' ')}
                  </span>
                </div>

                {seatLoading ? (
                  <p className="seat-message">Loading seat map...</p>
                ) : availableSeats.length === 0 ? (
                  <p className="seat-message">
                    Seat map is unavailable right now. You can continue without selecting seats.
                  </p>
                ) : (
                  <>
                    <div className="seat-legend">
                      <span><i className="seat-legend-free" /> Available</span>
                      <span><i className="seat-legend-selected" /> Selected</span>
                      <span><i className="seat-legend-taken" /> Unavailable</span>
                    </div>

                    <div className="seat-passengers">
                      {(booking.passengers || []).map((passenger, index) => (
                        <button
                          type="button"
                          key={passenger.id}
                          className={`seat-passenger-tab ${activeSeatPassengerId === passenger.id ? 'active' : ''}`}
                          onClick={() => setActiveSeatPassengerId(passenger.id)}
                        >
                          Traveller {index + 1}
                          <small>
                            {selectedSeatIds[passenger.id]
                              ? availableSeats.find(s => s.id === selectedSeatIds[passenger.id])?.seat_number || 'Selected'
                              : 'No seat'}
                          </small>
                        </button>
                      ))}
                    </div>

                    <div className="seat-map">
                      <div className="seat-map-label">FRONT OF AIRCRAFT</div>

                      {Array.from(new Set(availableSeats.map(s => s.row_number)))
                        .sort((a, b) => a - b)
                        .map(row => (
                          <div className="seat-row" key={row}>
                            <span className="seat-row-number">{row}</span>
                            {availableSeats
                              .filter(seat => seat.row_number === row)
                              .sort((a, b) => a.seat_letter.localeCompare(b.seat_letter))
                              .map(seat => {
                                const selectedByPassenger = Object.entries(selectedSeatIds)
                                  .find(([passengerId, seatId]) =>
                                    seatId === seat.id && passengerId !== activeSeatPassengerId
                                  )
                                const isCurrent = selectedSeatIds[activeSeatPassengerId] === seat.id
                                const unavailable = !seat.is_available && !isCurrent
                                const disabled = unavailable || Boolean(selectedByPassenger)

                                return (
                                  <button
                                    type="button"
                                    key={seat.id}
                                    disabled={disabled || !activeSeatPassengerId}
                                    title={`${seat.seat_number} آ· ${seat.seat_type.replaceAll('_', ' ')}`}
                                    className={`seat-button ${isCurrent ? 'selected' : ''} ${disabled ? 'unavailable' : ''}`}
                                    onClick={() => setSelectedSeatIds(previous => ({
                                      ...previous,
                                      [activeSeatPassengerId]: seat.id
                                    }))}
                                  >
                                    {seat.seat_number}
                                  </button>
                                )
                              })}
                          </div>
                        ))}
                    </div>

                    <div className="seat-picker-footer">
                      <span>
                        {(booking.passengers || []).filter(p => selectedSeatIds[p.id]).length}
                        {' / '}
                        {(booking.passengers || []).length} travellers assigned
                      </span>
                      <button
                        type="button"
                        className="btn btn-outline btn-small"
                        onClick={saveSeatSelection}
                        disabled={busy || !booking.passengers?.length ||
                          booking.passengers.some(p => !selectedSeatIds[p.id])}
                      >
                        Save seat selection
                      </button>
                    </div>
                  </>
                )}
              </div>
              {Array.isArray(booking.price?.lines) && booking.price.lines.length > 0 && (
                <div style={{ margin: '24px 0' }}>
                  <h3 style={{ marginBottom: 12 }}>Price breakdown</h3>

                  {booking.price.lines.map((line, index) => (
                    <div
                      key={`${line.line_type}-${index}`}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        gap: 16,
                        padding: '10px 0',
                        borderBottom: '1px solid #eee'
                      }}
                    >
                      <span>{line.description || line.line_type}</span>
                      <strong>
                        {line.amount == null
                          ? 'To be confirmed'
                          : money(line.amount, booking.currency)}
                      </strong>
                    </div>
                  ))}
                </div>
              )}

              <div className="summary-total">
                <small>Total to pay ط·آ¢ط¢آ· {booking.currency}</small>
                <strong>{money(booking.total_amount, booking.currency)}</strong>
              </div>

              <div className="notice-box">
                <ShieldCheck />
                This is a simulated payment for the university project.
                No card details are collected and no real money is charged.
              </div>

              <button className="btn btn-primary full" onClick={payNow} disabled={busy}>
                <CreditCard size={17} />
                {busy ? 'Processingط£آ¢أ¢â€ڑآ¬ط¢آ¦' : 'Pay with demo gateway'}
              </button>
            </div>
          </section>
        )}

        {page === 'confirmation' && booking && (
          <section className="content-page narrow">
            <div className="success-hero">
              <span><CheckCircle2 size={36} /></span>
              <span className="eyebrow">BOOKING CONFIRMED</span>
              <h1>Your journey is<br /><em>coming together.</em></h1>
              <p>Payment simulation successful. Your TRAVIO demo ticket is ready.</p>
            </div>

            <TicketView booking={booking} />

            <button className="btn btn-primary full" onClick={() => go('bookings')}>
              View all bookings <ArrowRight size={17} />
            </button>
          </section>
        )}

        {page === 'bookings' && (
          <section className="content-page">
            <PageTitle
              eyebrow="YOUR JOURNEYS"
              title="My bookings"
              subtitle="All your trips, tickets, and booking updates in one place."
            />

            {bookings.map(b => (
              <BookingCard
                key={b.id}
                booking={b}
                readinessBooking={readinessBookings[b.id]}
                readinessResults={readinessResults}
                readinessLoading={readinessLoading}
                onReadiness={() => loadReadinessBooking(b.id)}
                onCheckReadiness={checkTravelReadiness}
                onPay={async () => {
                  setBooking(await api.get(`/bookings/${b.id}/`))
                  go('checkout')
                }}
                onCancel={() => showCancel(b)}
                onTicket={async () => {
                  try {
                    const t = await api.get(`/bookings/${b.id}/ticket/`)
                    setBooking({ ...b, ticket: t })
                    go('ticket')
                  } catch (e) {
                    flash(errText(e))
                  }
                }}
              />
            ))}

            {!bookings.length && (
              <Empty
                icon={<Ticket />}
                title="No bookings yet"
                text="Your next adventure is waiting."
                action={() => go('home')}
                actionText="Find a flight"
              />
            )}
          </section>
        )}

        {page === 'ticket' && booking && (
          <section className="content-page narrow">
            <PageTitle
              eyebrow="E-TICKET"
              title="Your travel document"
              subtitle="A simulated ticket for the TRAVIO demonstration."
            />

            <TicketView booking={booking} ticket={booking.ticket} />

            <div className="notice-box">
              <AlertCircle />
              This is a simulated e-ticket. It is not valid for real-world travel.
            </div>

            <button className="btn btn-outline full" onClick={() => go('bookings')}>
              Back to bookings
            </button>
          </section>
        )}

        {page === 'cancel' && booking && (
          <section className="content-page narrow">
            <PageTitle
              eyebrow="CANCELLATION"
              title="Review your refund"
              subtitle="Check the estimate before confirming cancellation."
            />

            <div className="white-card">
              <div className="summary-total">
                <small>Estimated refund</small>
                <strong>
                  {money(cancelEstimate?.total_refund, cancelEstimate?.currency || booking.currency)}
                </strong>
              </div>

              <p>{(cancelEstimate?.explanation || []).join(' ')}</p>

              <div className="notice-box">
                <AlertCircle />
                Cancellation is final once processed. The server checks that the refund estimate has not changed.
              </div>

              <button className="btn btn-danger full" onClick={cancelBooking} disabled={busy}>
                Confirm cancellation
              </button>

              <button className="btn btn-ghost full" onClick={() => go('bookings')}>
                Keep my booking
              </button>
            </div>
          </section>
        )}

        {page === 'notifications' && (
          <section className="content-page">
            <PageTitle
              eyebrow="UPDATES"
              title="Notifications"
              subtitle="Important updates about your bookings and journeys."
            />

            {notifications.map(n => (
              <div className="notification-row" key={n.id}>
                <span className="feature-icon"><Bell /></span>
                <span>
                  <b>{n.title || 'TRAVIO update'}</b>
                  <p>{n.message || n.body}</p>
                  <small>{date(n.created_at)}</small>
                </span>

                <button
                  className="btn btn-ghost"
                  onClick={async () => {
                    await api.post(`/notifications/${n.id}/read/`, {})
                    loadNotifications()
                  }}
                >
                  Mark read
                </button>
              </div>
            ))}

            {!notifications.length && (
              <Empty
                icon={<Bell />}
                title="You're all caught up"
                text="New booking updates will appear here."
              />
            )}
          </section>
        )}

        {page === 'staff' && (
          <section className="content-page">
            <PageTitle
              eyebrow="AIRLINE WORKSPACE"
              title="Airline operations"
              subtitle="Manage your flight schedules and fares, and review bookings for your airline."
            />

            <AirlineWorkspace />

            <div className="aw-bookings-heading">
              <h2>Booking operations</h2>
              <p>Passenger information is limited to operational needs.</p>
            </div>

            {airlineBookings.map(b => <BookingCard key={b.id} booking={b} />)}

            {!airlineBookings.length && (
              <Empty
                icon={<LayoutDashboard />}
                title="No active bookings"
                text="Bookings for your airline will appear here."
              />
            )}
          </section>
        )}

        {page === 'admin' && (
          <section className="content-page">
            <PageTitle
              eyebrow="ADMINISTRATION"
              title="Platform overview"
              subtitle="Monitor bookings across the TRAVIO demo platform."
            />

            <div className="stats-grid">
              <Stat label="Bookings loaded" value={adminBookings.length} />
              <Stat label="Confirmed" value={adminBookings.filter(b => b.status === 'CONFIRMED').length} />
              <Stat label="Pending payment" value={adminBookings.filter(b => b.status === 'PENDING_PAYMENT').length} />
            </div>

            {adminBookings.map(b => <BookingCard key={b.id} booking={b} />)}

            <AdminAirlines />
          </section>
        )}
      </main>

      <footer>
        <div className="footer-brand">
          <span className="brand-mark"><Plane size={17} /></span>
          <b>TRAVIO</b>
        </div>
        <span>Travel with clarity.</span>
        <small>University project ط·آ¢ط¢آ· Simulated flights and payments</small>
      </footer>
    </div>
  )
}

function PageTitle({ eyebrow, title, subtitle }) {
  return (
    <div className="page-title">
      <span className="eyebrow">{eyebrow}</span>
      <h1>{title}</h1>
      {subtitle && <p>{subtitle}</p>}
    </div>
  )
}

function FlightCard({ row, onChoose, detailed = false }) {
  const f = row.flight || row
  const fare = row.fare

  return (
    <article className="flight-card">
      <div className="airline-col">
        <div className="airline-logo">{f.airline?.code || 'ط£آ¢ط¥â€œط«â€ '}</div>
        <span>
          <b>{f.airline?.name || 'Airline'}</b>
          <small>{f.flight_number}</small>
        </span>
      </div>

      <div className="flight-route">
        <div>
          <strong>{new Date(f.departure_at).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })}</strong>
          <small>{f.origin?.iata_code}</small>
          <span>{f.origin?.city}</span>
        </div>

        <div className="flight-duration">
          <small>{Math.floor((f.duration_minutes || 0) / 60)}h {(f.duration_minutes || 0) % 60}m</small>
          <span className="route-track"><i /><Plane size={14} /><i /></span>
          <small>Nonstop</small>
        </div>

        <div>
          <strong>{new Date(f.arrival_at).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })}</strong>
          <small>{f.destination?.iata_code}</small>
          <span>{f.destination?.city}</span>
        </div>
      </div>

      <div className="flight-price">
        <small>FROM / PERSON</small>
        <strong>
          {money(
            row.price_quote?.total ||
            fare?.price_preview?.total ||
            Number(fare?.base_fare || 0) + Number(fare?.taxes || 0),
            fare?.currency || 'USD'
          )}
        </strong>
        <small>{fare?.cabin_class?.replaceAll('_', ' ') || 'Selected fare'}</small>

        {onChoose && (
          <button className="btn btn-primary btn-small" onClick={onChoose}>
            View flight <ChevronRight size={15} />
          </button>
        )}
      </div>

      {detailed && (
        <div className="flight-meta">
          <span><Clock3 size={14} /> {date(f.departure_at)}</span>
          <span><Luggage size={14} /> Baggage allowance shown per fare</span>
          <span><ShieldCheck size={14} /> Simulated schedule</span>
        </div>
      )}
    </article>
  )
}

function BookingCard({
  booking: b,
  onPay,
  onCancel,
  onTicket,
  readinessBooking: rb,
  readinessResults,
  readinessLoading,
  onReadiness,
  onCheckReadiness
}) {
  return (
    <article className="booking-card">
      <div className="booking-head">
        <span className={`status-pill ${b.status?.toLowerCase()}`}>
          {b.status?.replaceAll('_', ' ')}
        </span>
        <small>PNR <b>{b.pnr}</b></small>
      </div>

      <div className="booking-main">
        <div>
          <span className="airport-code">{b.flight?.origin?.iata_code}</span>
          <small>{b.flight?.origin?.city}</small>
        </div>

        <div className="booking-line"><Plane size={17} /><i /></div>

        <div>
          <span className="airport-code">{b.flight?.destination?.iata_code}</span>
          <small>{b.flight?.destination?.city}</small>
        </div>

        <div className="booking-amount">
          <strong>{money(b.total_amount, b.currency)}</strong>
          <small>
            {b.cabin_class?.replaceAll('_', ' ')} ط·آ¢ط¢آ·
            {' '}
            {b.passenger_count || b.passengers?.length || 1} traveller(s)
          </small>
        </div>
      </div>

      <div className="booking-foot">
        <span>{b.flight?.flight_number} ط·آ¢ط¢آ· {date(b.flight?.departure_at)}</span>

        <div>
          {onPay && b.status === 'PENDING_PAYMENT' && (
            <button className="btn btn-primary btn-small" onClick={onPay}>Pay now</button>
          )}

          {onTicket && b.status === 'CONFIRMED' && (
            <button className="btn btn-outline btn-small" onClick={onTicket}>View ticket</button>
          )}

          {onCancel && b.status !== 'CANCELLED' && b.can_cancel !== false && (
            <button className="btn btn-ghost btn-small" onClick={onCancel}>Cancel</button>
          )}
        </div>
      </div>

      {onReadiness && b.status !== 'CANCELLED' && (
        <div style={{ marginTop: 16, paddingTop: 14, borderTop: '1px solid #e5e7eb' }}>
          {!rb ? (
            <button
              className="btn btn-outline btn-small"
              onClick={onReadiness}
            >
              Check travel readiness
            </button>
          ) : (
            <div>
              <strong>Travel readiness ط¢آ· Demo check</strong>

              {(rb.passengers || []).map(p => {
                const key = `${b.id}:${p.id}`
                const result = readinessResults?.[key]
                const loading = readinessLoading?.[key]

                return (
                  <div key={p.id} style={{ marginTop: 12 }}>
                    <strong>{p.first_name} {p.last_name}</strong>

                    <button
                      className="btn btn-outline btn-small"
                      disabled={loading}
                      onClick={() => onCheckReadiness(b.id, p.id)}
                    >
                      {loading ? 'Checking...' : 'Check documents'}
                    </button>

                    {result && (
                      <div style={{ marginTop: 8 }}>
                        <strong>{result.outcome?.replaceAll('_', ' ')}</strong>

                        {result.findings?.map((finding, index) => (
                          <p key={index}>
                            {finding.document_type}: {finding.message}
                          </p>
                        ))}

                        <small>{result.scope_note}</small>
                        <p><small>{result.disclaimer}</small></p>
                      </div>
                    )}
                  </div>
                )
              })}

              <p>
                <small>
                  Simulated check only. Visa rules and permission to enter are not checked.
                </small>
              </p>
            </div>
          )}
        </div>
      )}
    </article>
  )
}

function TicketView({ booking: b, ticket }) {
  const flight = ticket?.flight || b.flight

  return (
    <div className="ticket-card">
      <div className="ticket-top">
        <div className="ticket-brand"><Plane /> TRAVIO</div>
        <span>DEMO E-TICKET</span>
      </div>

      <div className="ticket-pnr">
        <small>BOOKING REFERENCE</small>
        <strong>{ticket?.pnr || b.pnr}</strong>
      </div>

      <div className="ticket-route">
        <div>
          <small>FROM</small>
          <strong>{flight?.origin?.iata_code}</strong>
          <span>{flight?.origin?.city}</span>
        </div>

        <Plane />

        <div>
          <small>TO</small>
          <strong>{flight?.destination?.iata_code}</strong>
          <span>{flight?.destination?.city}</span>
        </div>
      </div>

      <div className="ticket-details">
        <div><small>FLIGHT</small><b>{flight?.flight_number}</b></div>
        <div><small>DEPARTURE</small><b>{date(flight?.departure_at)}</b></div>
        <div><small>CLASS</small><b>{b.cabin_class?.replaceAll('_', ' ')}</b></div>
        <div><small>STATUS</small><b>{b.status}</b></div>
      </div>

      <div className="ticket-passengers">
        <small>TRAVELLERS</small>
        {(ticket?.passengers || b.passengers || []).map((p, i) => (
          <div key={i}>
            <b>{p.name || `${p.first_name} ${p.last_name}`}</b>
            <span>
              {p.ticket_number || 'Ticket pending'}
              {(p.seat_assignment?.seat_number || b.passengers?.[i]?.seat_assignment?.seat_number)
                ? ` آ· Seat ${p.seat_assignment?.seat_number || b.passengers?.[i]?.seat_assignment?.seat_number}`
                : ''}
            </span>
          </div>
        ))}
      </div>

      <div className="ticket-bottom">
        {ticket?.notice || 'Simulated ticket ط£آ¢أ¢â€ڑآ¬أ¢â‚¬â€Œ not valid for real travel.'}
      </div>
    </div>
  )
}

function Empty({ icon, title, text, action, actionText }) {
  return (
    <div className="empty-state">
      <span>{icon}</span>
      <h3>{title}</h3>
      <p>{text}</p>
      {action && (
        <button className="btn btn-outline" onClick={action}>
          {actionText || 'Continue'}
        </button>
      )}
    </div>
  )
}

function Stat({ label, value }) {
  return (
    <div className="stat-card">
      <small>{label}</small>
      <strong>{value}</strong>
    </div>
  )
}

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error('TRAVIO React Error:', error, info)
  }

  render() {
    if (this.state.error) {
      return (
        <div style={{ padding: 30, color: '#b42318', background: '#fff' }}>
          <h2>Something went wrong</h2>
          <pre style={{ whiteSpace: 'pre-wrap' }}>
            {this.state.error.message}
          </pre>
        </div>
      )
    }

    return this.props.children
  }
}

createRoot(document.getElementById('root')).render(
  <ErrorBoundary>
    <App />
  </ErrorBoundary>
)











