import React, { useEffect, useState } from 'react'
import { api } from './api'

const emptyAirline = {
  code: '',
  name: '',
  country_code: 'EG',
  is_active: true
}

const emptyStaff = {
  email: '',
  password: '',
  first_name: '',
  last_name: ''
}

export default function AdminAirlines() {
  const [airlines, setAirlines] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [editingId, setEditingId] = useState(null)
  const [airlineForm, setAirlineForm] = useState(emptyAirline)
  const [staffAirlineId, setStaffAirlineId] = useState('')
  const [staffForm, setStaffForm] = useState(emptyStaff)

  async function loadAirlines() {
    setError('')
    try {
      const data = await api.get('/admin/airlines/')
      const items = Array.isArray(data) ? data : (data.results || [])
      setAirlines(items)
      setStaffAirlineId(current =>
        current || String(items.find(item => item.is_active)?.id || '')
      )
    } catch (e) {
      setError(e.message || 'Could not load airlines.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAirlines()
  }, [])

  function resetAirlineForm() {
    setAirlineForm(emptyAirline)
    setEditingId(null)
  }

  function startEdit(airline) {
    setEditingId(airline.id)
    setAirlineForm({
      code: airline.code,
      name: airline.name,
      country_code: airline.country_code,
      is_active: airline.is_active
    })
    setError('')
    setSuccess('')
  }

  async function saveAirline(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setSuccess('')

    const payload = {
      ...airlineForm,
      code: airlineForm.code.trim().toUpperCase(),
      name: airlineForm.name.trim(),
      country_code: airlineForm.country_code.trim().toUpperCase()
    }

    try {
      if (editingId) {
        await api.patch(`/admin/airlines/${editingId}/`, payload)
        setSuccess('Airline updated successfully.')
      } else {
        await api.post('/admin/airlines/', payload)
        setSuccess('Airline created successfully.')
      }

      resetAirlineForm()
      await loadAirlines()
    } catch (e) {
      setError(e.message || 'Could not save airline.')
    } finally {
      setBusy(false)
    }
  }

  async function toggleAirline(airline) {
    const action = airline.is_active ? 'deactivate' : 'activate'

    if (!window.confirm(`Are you sure you want to ${action} ${airline.name}?`)) {
      return
    }

    setBusy(true)
    setError('')
    setSuccess('')

    try {
      await api.patch(`/admin/airlines/${airline.id}/`, {
        is_active: !airline.is_active
      })
      setSuccess(`Airline ${action}d successfully.`)
      await loadAirlines()
    } catch (e) {
      setError(e.message || 'Could not update airline status.')
    } finally {
      setBusy(false)
    }
  }

  async function createStaff(event) {
    event.preventDefault()

    if (!staffAirlineId) {
      setError('Choose an airline first.')
      return
    }

    setBusy(true)
    setError('')
    setSuccess('')

    try {
      const result = await api.post(
        `/admin/airlines/${staffAirlineId}/staff/`,
        staffForm
      )

      setSuccess(`Staff account created: ${result.email}`)
      setStaffForm(emptyStaff)
    } catch (e) {
      setError(e.message || 'Could not create staff account.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="aa-workspace">
      <div className="aa-heading">
        <div>
          <span className="aa-eyebrow">PLATFORM MANAGEMENT</span>
          <h2>Airlines management</h2>
          <p>Register airlines, update their information and manage access.</p>
        </div>
        <span className="aa-count">{airlines.length} airlines</span>
      </div>

      {error && <div className="aa-message aa-error">{error}</div>}
      {success && <div className="aa-message aa-success">{success}</div>}

      <div className="aa-grid">
        <div className="aa-panel">
          <h3>{editingId ? 'Edit airline' : 'Add an airline'}</h3>
          <p className="aa-muted">
            Airline codes must contain exactly two uppercase letters or numbers.
          </p>

          <form onSubmit={saveAirline} className="aa-form">
            <label>
              Airline code
              <input
                required
                minLength={2}
                maxLength={2}
                pattern="[A-Za-z0-9]{2}"
                value={airlineForm.code}
                onChange={e => setAirlineForm(v => ({ ...v, code: e.target.value.toUpperCase() }))}
                placeholder="X1"
              />
            </label>

            <label>
              Airline name
              <input
                required
                maxLength={120}
                value={airlineForm.name}
                onChange={e => setAirlineForm(v => ({ ...v, name: e.target.value }))}
                placeholder="Airline name"
              />
            </label>

            <label>
              Country code
              <input
                required
                minLength={2}
                maxLength={2}
                pattern="[A-Za-z]{2}"
                value={airlineForm.country_code}
                onChange={e => setAirlineForm(v => ({ ...v, country_code: e.target.value.toUpperCase() }))}
                placeholder="EG"
              />
            </label>

            <label className="aa-check">
              <input
                type="checkbox"
                checked={airlineForm.is_active}
                onChange={e => setAirlineForm(v => ({ ...v, is_active: e.target.checked }))}
              />
              Active airline
            </label>

            <div className="aa-actions">
              <button className="aa-primary" disabled={busy}>
                {busy ? 'Saving...' : editingId ? 'Save changes' : 'Add airline'}
              </button>
              {editingId && (
                <button type="button" className="aa-secondary" onClick={resetAirlineForm}>
                  Cancel
                </button>
              )}
            </div>
          </form>
        </div>

        <div className="aa-panel">
          <h3>Registered airlines</h3>
          <p className="aa-muted">Review and update airline records.</p>

          {loading ? (
            <p className="aa-muted">Loading airlines...</p>
          ) : airlines.length ? (
            <div className="aa-list">
              {airlines.map(airline => (
                <article className="aa-airline" key={airline.id}>
                  <div className="aa-airline-info">
                    <span className="aa-code">{airline.code}</span>
                    <div>
                      <strong>{airline.name}</strong>
                      <small>{airline.country_code}</small>
                    </div>
                    <span className={`aa-status ${airline.is_active ? 'active' : 'inactive'}`}>
                      {airline.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </div>

                  <div className="aa-actions">
                    <button
                      type="button"
                      className="aa-secondary"
                      disabled={busy}
                      onClick={() => startEdit(airline)}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="aa-secondary"
                      disabled={busy}
                      onClick={() => toggleAirline(airline)}
                    >
                      {airline.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <p className="aa-muted">No airlines found.</p>
          )}
        </div>
      </div>

      <div className="aa-panel aa-staff-panel">
        <div>
          <span className="aa-eyebrow">ACCESS MANAGEMENT</span>
          <h3>Create airline staff account</h3>
          <p className="aa-muted">
            The new account will automatically receive the Airline Staff role
            and membership in the selected airline.
          </p>
        </div>

        <form onSubmit={createStaff} className="aa-form">
          <label>
            Airline
            <select
              required
              value={staffAirlineId}
              onChange={e => setStaffAirlineId(e.target.value)}
            >
              <option value="">Choose an airline</option>
              {airlines.filter(a => a.is_active).map(airline => (
                <option key={airline.id} value={airline.id}>
                  {airline.name} ({airline.code})
                </option>
              ))}
            </select>
          </label>

          <div className="aa-fields">
            <label>
              First name
              <input
                required
                maxLength={100}
                value={staffForm.first_name}
                onChange={e => setStaffForm(v => ({ ...v, first_name: e.target.value }))}
              />
            </label>

            <label>
              Last name
              <input
                required
                maxLength={100}
                value={staffForm.last_name}
                onChange={e => setStaffForm(v => ({ ...v, last_name: e.target.value }))}
              />
            </label>
          </div>

          <label>
            Email
            <input
              required
              type="email"
              maxLength={254}
              value={staffForm.email}
              onChange={e => setStaffForm(v => ({ ...v, email: e.target.value }))}
            />
          </label>

          <label>
            Password
            <input
              required
              type="password"
              maxLength={128}
              value={staffForm.password}
              onChange={e => setStaffForm(v => ({ ...v, password: e.target.value }))}
            />
          </label>

          <button className="aa-primary" disabled={busy || !airlines.some(a => a.is_active)}>
            {busy ? 'Creating...' : 'Create staff account'}
          </button>
        </form>
      </div>
    </section>
  )
}
