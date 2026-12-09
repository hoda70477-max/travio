
const BASE = import.meta.env.VITE_API_BASE || ''

let accessToken = null

export const setAccess = value => {
  accessToken = value
}

export const getAccess = () => accessToken

export function csrfToken() {
  return document.cookie
    .split('; ')
    .find(x => x.startsWith('csrftoken='))
    ?.split('=')
    .slice(1)
    .join('=') || ''
}

async function request(path, options = {}, retry = true) {
  const headers = new Headers(options.headers || {})

  if (options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }

  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`)
  }

  const method = (options.method || 'GET').toUpperCase()

  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    headers.set('X-CSRFToken', decodeURIComponent(csrfToken()))
  }

  const res = await fetch(`${BASE}/api/v1${path}`, {
    ...options,
    method,
    headers,
    credentials: 'include'
  })

  if (res.status === 401 && retry && accessToken && !path.startsWith('/auth/')) {
    try {
      await refresh()
      return request(path, options, false)
    } catch {
      setAccess(null)
    }
  }

  if (res.status === 204) {
    return null
  }

  const data = await res.json().catch(() => ({}))

  if (!res.ok) {
    const fieldErrors = Object.entries(data.errors || {})
      .map(([key, value]) =>
        `${key}: ${Array.isArray(value) ? value.join(', ') : value}`
      )
      .join('\n')

    const detail = [
      data.detail || data.title,
      fieldErrors
    ]
      .filter(Boolean)
      .join('\n') || `Request failed (${res.status})`

    throw new Error(detail)
  }

  return data
}

export const api = {
  get: path => request(path),

  post: (path, body, headers = {}) =>
    request(path, {
      method: 'POST',
      body: JSON.stringify(body),
      headers
    }),

  put: (path, body) =>
    request(path, { method: 'PUT', body: JSON.stringify(body) }),

  patch: (path, body) =>
    request(path, {
      method: 'PATCH',
      body: JSON.stringify(body)
    }),

  del: path =>
    request(path, {
      method: 'DELETE'
    })
}

export async function initCsrf() {
  await fetch(`${BASE}/api/v1/auth/csrf/`, {
    credentials: 'include'
  })
}

export async function refresh() {
  await initCsrf()

  const result = await request(
    '/auth/refresh/',
    {
      method: 'POST',
      body: '{}'
    },
    false
  )

  setAccess(result.access)
  return result
}

export async function login(email, password) {
  await initCsrf()

  const result = await api.post('/auth/login/', {
    email,
    password
  })

  setAccess(result.access)
  return result.user
}

export async function register(payload) {
  await initCsrf()

  const result = await api.post('/auth/register/', payload)

  setAccess(result.access)
  return result.user
}

export async function logout() {
  try {
    await api.post('/auth/logout/', {})
  } finally {
    setAccess(null)
  }
}
