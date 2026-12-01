const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')
const TOKEN_KEY = 'dabbadrop_jwt_token'
let refreshInFlight = null

function apiUrl(path) {
  return path.startsWith('http') ? path : `${API_BASE}${path}`
}

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_KEY)
  }
}

async function tryRefreshAccessToken() {
  if (refreshInFlight) return refreshInFlight
  refreshInFlight = (async () => {
    try {
      const res = await fetch(apiUrl('/api/auth/refresh'), {
        method: 'POST',
        credentials: 'include',
      })
      if (!res.ok) return null
      const data = await res.json()
      if (data?.access_token) {
        setStoredToken(data.access_token)
        return data.access_token
      }
      return null
    } catch {
      return null
    } finally {
      refreshInFlight = null
    }
  })()
  return refreshInFlight
}

async function request(path, options = {}) {
  const token = options.token ?? getStoredToken()
  const headers = new Headers(options.headers || {})
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  let res = await fetch(apiUrl(path), {
    ...options,
    credentials: 'include',
    headers,
  })

  const skipRefreshPaths = [
    '/api/auth/refresh',
    '/api/auth/login',
    '/api/auth/register',
    '/api/auth/otp/verify',
    '/api/auth/demo-session',
  ]
  if (
    res.status === 401 &&
    !options._retried &&
    options.token === undefined &&
    !skipRefreshPaths.some((p) => path.startsWith(p))
  ) {
    const freshToken = await tryRefreshAccessToken()
    if (freshToken) {
      const retryHeaders = new Headers(options.headers || {})
      retryHeaders.set('Authorization', `Bearer ${freshToken}`)
      if (!(options.body instanceof FormData) && !retryHeaders.has('Content-Type')) {
        retryHeaders.set('Content-Type', 'application/json')
      }
      res = await fetch(apiUrl(path), {
        ...options,
        _retried: true,
        credentials: 'include',
        headers: retryHeaders,
      })
    }
  }

  const isJson = res.headers.get('content-type')?.includes('application/json')
  const data = isJson ? await res.json() : await res.text()
  if (!res.ok) {
    const message = typeof data === 'object' && data?.detail ? data.detail : `Request failed (${res.status})`
    const err = new Error(message)
    err.status = res.status
    throw err
  }
  return data
}

export const api = {
  demoSession: (role, city = 'dehradun') =>
    request('/api/auth/demo-session', {
      method: 'POST',
      token: '',
      body: JSON.stringify({ role, city }),
    }),
  login: (email, password) =>
    request('/api/auth/login', {
      method: 'POST',
      token: '',
      body: JSON.stringify({ email, password }),
    }),
  register: (payload) =>
    request('/api/auth/register', {
      method: 'POST',
      token: '',
      body: JSON.stringify(payload),
    }),
  requestOtp: (purpose, identifier) =>
    request('/api/auth/otp/request', {
      method: 'POST',
      token: '',
      body: JSON.stringify({ purpose, identifier }),
    }),
  verifyOtp: (identifier, otp) =>
    request('/api/auth/otp/verify', {
      method: 'POST',
      token: '',
      body: JSON.stringify({ purpose: 'register', identifier, otp }),
    }),
  resetPassword: (identifier, otp, new_password) =>
    request('/api/auth/password-reset', {
      method: 'POST',
      token: '',
      body: JSON.stringify({ identifier, otp, new_password }),
    }),
  logout: () =>
    request('/api/auth/logout', {
      method: 'POST',
    }),
  getMe: () => request('/api/auth/me'),
  presignMedia: (folder, content_type, size_bytes) =>
    request('/api/media/presign', {
      method: 'POST',
      body: JSON.stringify({ folder, content_type, size_bytes }),
    }),
  uploadViaPresign: async (folder, file) => {
    const presign = await api.presignMedia(
      folder,
      file.type || 'image/jpeg',
      file.size
    )
    const headers = { ...(presign.headers || {}) }
    if (presign.storage_backend === 'local') {
      const token = getStoredToken()
      if (token) headers.Authorization = `Bearer ${token}`
    }
    const putRes = await fetch(presign.upload_url, {
      method: presign.method || 'PUT',
      credentials: 'include',
      headers,
      body: file,
    })
    if (!putRes.ok) {
      throw new Error(`Media upload failed (${putRes.status})`)
    }
    return presign.object_key
  },
  submitKyc: (formData) =>
    request('/api/kyc/submit', {
      method: 'POST',
      body: formData,
    }),
  getCityNgos: (city, q = '') =>
    request(`/api/partners/ngos?city=${encodeURIComponent(city)}${q ? `&q=${encodeURIComponent(q)}` : ''}`),
  onboardPartner: (payload) =>
    request('/api/partners/onboard', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  verifyFssai: (fssai_license) =>
    request('/api/partners/verify-fssai', {
      method: 'POST',
      body: JSON.stringify({ fssai_license }),
    }),
  verifyGstin: (gstin, city) =>
    request('/api/partners/verify-gstin', {
      method: 'POST',
      body: JSON.stringify({ gstin, city }),
    }),
  presignPrivateMedia: (folder, content_type, size_bytes) =>
    request('/api/media/presign-private', {
      method: 'POST',
      body: JSON.stringify({ folder, content_type, size_bytes }),
    }),
  uploadPrivateViaPresign: async (folder, file) => {
    const presign = await api.presignPrivateMedia(
      folder,
      file.type || 'application/pdf',
      file.size
    )
    const headers = { ...(presign.headers || {}) }
    if (presign.storage_backend === 'local') {
      const token = getStoredToken()
      if (token) headers.Authorization = `Bearer ${token}`
    }
    const putRes = await fetch(presign.upload_url, {
      method: presign.method || 'PUT',
      credentials: 'include',
      headers,
      body: file,
    })
    if (!putRes.ok) {
      throw new Error(`Private certificate upload failed (${putRes.status})`)
    }
    return presign.object_key
  },
  getAdminPartnerDocumentUrl: (partnerId, overrideToken) =>
    request(`/api/admin/partners/${partnerId}/document-url`, {
      token: overrideToken,
    }),
  startDigiLockerKyc: () => request('/api/kyc/digilocker/start'),
  completeDigiLockerCallback: (url) => request(url),
  getListings: (city, lat, lng) => {
    const params = new URLSearchParams({ city })
    if (lat != null && lng != null) {
      params.set('lat', String(lat))
      params.set('lng', String(lng))
    }
    return request(`/api/listings?${params.toString()}`)
  },
  createListing: (formData) =>
    request('/api/listings', {
      method: 'POST',
      body: formData,
    }),
  claimListing: (listingId, overrideToken) =>
    request(`/api/listings/${listingId}/claim`, {
      method: 'POST',
      token: overrideToken,
    }),
  verifyPin: (listingId, pin, overrideToken) =>
    request(`/api/listings/${listingId}/verify-pin`, {
      method: 'POST',
      token: overrideToken,
      body: JSON.stringify({ pin }),
    }),
  rateOrReport: (payload, overrideToken) =>
    request('/api/moderation/rate-or-report', {
      method: 'POST',
      token: overrideToken,
      body: JSON.stringify(payload),
    }),
  getAdminModeration: (overrideToken) =>
    request('/api/admin/moderation', {
      token: overrideToken,
    }),
  resolveModeration: (entityId, entity_type, action, overrideToken) =>
    request(`/api/admin/moderation/${entityId}`, {
      method: 'PATCH',
      token: overrideToken,
      body: JSON.stringify({ entity_type, action }),
    }),
  getCityAnalytics: () => request('/api/analytics/cities'),
  sponsorThali: (payload) =>
    request('/api/donations/thali', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  createDonationOrder: (payload) =>
    request('/api/donations/create-order', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getDonationStatus: (orderId) => request(`/api/donations/${encodeURIComponent(orderId)}/status`),
  createChatThread: (ngo_org_id, listing_id = null) =>
    request('/api/chat/threads', {
      method: 'POST',
      body: JSON.stringify({ ngo_org_id, listing_id }),
    }),
  getChatThreads: () => request('/api/chat/threads'),
  getChatMessages: (threadId) => request(`/api/chat/threads/${threadId}/messages`),
  getNotifications: () => request('/api/notifications'),
  markNotificationRead: (id) =>
    request(`/api/notifications/${id}/read`, { method: 'PATCH' }),
  markAllNotificationsRead: () =>
    request('/api/notifications/read-all', { method: 'POST' }),
  getDpdpNotice: () => request('/api/compliance/notice'),
  getConsents: () => request('/api/compliance/consents'),
  grantConsent: (purpose) =>
    request('/api/compliance/consent', {
      method: 'POST',
      body: JSON.stringify({ purpose }),
    }),
  withdrawConsent: (purpose) =>
    request('/api/compliance/consent/withdraw', {
      method: 'POST',
      body: JSON.stringify({ purpose }),
    }),
  exportMyData: () => request('/api/compliance/export'),
  eraseMyAccount: () =>
    request('/api/compliance/erase-account', {
      method: 'POST',
    }),
}
