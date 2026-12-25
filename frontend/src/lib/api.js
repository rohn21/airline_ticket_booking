const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

const ACCESS_TOKEN_KEY = 'aeroway_access_token';
const REFRESH_TOKEN_KEY = 'aeroway_refresh_token';

export const tokenStorage = {
  getAccess: () => localStorage.getItem(ACCESS_TOKEN_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_TOKEN_KEY),
  setTokens: ({ access, refresh }) => {
    if (access) localStorage.setItem(ACCESS_TOKEN_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
  },
  clear: () => {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  },
};

function parseErrorMessage(payload, fallback = 'Request failed') {
  if (!payload) return fallback;
  if (typeof payload === 'string') return payload;
  if (payload.detail) return payload.detail;
  if (payload.message) return payload.message;
  if (payload.error && typeof payload.error === 'string') return payload.error;
  if (payload.non_field_errors?.[0]) return payload.non_field_errors[0];
  const firstKey = Object.keys(payload)[0];
  if (firstKey) {
    const val = payload[firstKey];
    if (Array.isArray(val) && val[0]) return `${firstKey}: ${val[0]}`;
    if (typeof val === 'string') return `${firstKey}: ${val}`;
  }
  return fallback;
}

async function refreshAccessToken() {
  const refresh = tokenStorage.getRefresh();
  if (!refresh) return null;
  try {
    const res = await fetch(`${API_BASE}/auth/token/refresh/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh }),
    });
    if (!res.ok) {
      tokenStorage.clear();
      return null;
    }
    const data = await res.json();
    if (data.access) {
      tokenStorage.setTokens({ access: data.access, refresh: data.refresh });
      return data.access;
    }
    return null;
  } catch {
    return null;
  }
}

export async function apiRequest(path, options = {}, retryOn401 = true) {
  const { auth = false, headers = {}, body, responseType = 'json', ...rest } = options;
  const reqHeaders = { ...headers };

  if (body && !(body instanceof FormData) && !reqHeaders['Content-Type']) {
    reqHeaders['Content-Type'] = 'application/json';
  }

  if (auth) {
    const token = tokenStorage.getAccess();
    if (token) {
      reqHeaders.Authorization = `Bearer ${token}`;
    }
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers: reqHeaders,
    body: body && !(body instanceof FormData) && typeof body !== 'string' ? JSON.stringify(body) : body,
  });

  if (res.status === 401 && auth && retryOn401) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      return apiRequest(path, options, false);
    }
  }

  if (!res.ok) {
    let errPayload = null;
    try {
      errPayload = await res.json();
    } catch {
      errPayload = await res.text().catch(() => null);
    }
    const error = new Error(parseErrorMessage(errPayload, `HTTP ${res.status}`));
    error.status = res.status;
    error.payload = errPayload;
    throw error;
  }

  if (res.status === 204) return null;
  if (responseType === 'blob') return res.blob();
  return res.json();
}

export function unwrapList(data) {
  if (!data) return [];
  if (Array.isArray(data)) return data;
  if (Array.isArray(data.results)) return data.results;
  return [];
}

export const authApi = {
  login: (credentials) =>
    apiRequest('/auth/login/', { method: 'POST', body: credentials }),
  register: (payload) =>
    apiRequest('/auth/registration/', { method: 'POST', body: payload }),
  logout: () =>
    apiRequest('/auth/logout/', { method: 'POST', auth: true }),
  getProfile: () =>
    apiRequest('/me/', { method: 'GET', auth: true }),
  updateProfile: (payload) =>
    apiRequest('/me/', { method: 'PATCH', auth: true, body: payload }),
};

export const flightsApi = {
  listAirports: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return apiRequest(`/airports/${qs ? `?${qs}` : ''}`);
  },
  listFlights: (params = {}) => {
    const clean = Object.fromEntries(
      Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
    );
    const qs = new URLSearchParams(clean).toString();
    return apiRequest(`/flights/${qs ? `?${qs}` : ''}`);
  },
  getFlight: (id) => apiRequest(`/flights/${id}/`),
  getSeatMap: (id) => apiRequest(`/flights/${id}/seat-map/`),
};

export const bookingsApi = {
  listBookings: () => apiRequest('/bookings/', { auth: true }),
  getBooking: (id) => apiRequest(`/bookings/${id}/`, { auth: true }),
  createBooking: (payload) =>
    apiRequest('/bookings/', { method: 'POST', auth: true, body: payload }),
  confirmBooking: (id) =>
    apiRequest(`/bookings/${id}/confirm/`, { method: 'POST', auth: true }),
  cancelBooking: (id, reason = 'Customer requested cancellation') =>
    apiRequest(`/bookings/${id}/cancel/`, { method: 'POST', auth: true, body: { reason } }),
  checkIn: (id, payload = {}) =>
    apiRequest(`/bookings/${id}/check-in/`, { method: 'POST', auth: true, body: payload }),
  changeSeat: (id, payload) =>
    apiRequest(`/bookings/${id}/change-seat/`, { method: 'POST', auth: true, body: payload }),
  guestLookup: ({ pnr, email }) =>
    apiRequest('/bookings/lookup/', { method: 'POST', body: { pnr, email } }),
  guestCheckIn: ({ pnr, email, seats }) =>
    apiRequest('/bookings/lookup/check-in/', {
      method: 'POST',
      body: { pnr, email, ...(seats ? { seats } : {}) },
    }),
  guestCancel: ({ pnr, email, reason = 'Guest cancellation' }) =>
    apiRequest('/bookings/lookup/cancel/', {
      method: 'POST',
      body: { pnr, email, reason },
    }),
  getGuestTicketUrl: ({ pnr, email }) =>
    `${API_BASE}/bookings/lookup/ticket/?pnr=${encodeURIComponent(pnr)}&email=${encodeURIComponent(email)}`,
};

export const paymentsApi = {
  createOrder: ({ booking_id, provider = 'mock' }) =>
    apiRequest('/payments/create-order/', {
      method: 'POST',
      auth: true,
      body: { booking_id, provider },
    }),
  verifyPayment: ({ order_id, transaction_id = '', payment_method = 'card' }) =>
    apiRequest('/payments/verify/', {
      method: 'POST',
      auth: true,
      body: { order_id, transaction_id, payment_method },
    }),
};

export const ticketsApi = {
  downloadTicketBlob: (pnr) =>
    apiRequest(`/tickets/${encodeURIComponent(pnr)}/download/`, {
      auth: true,
      responseType: 'blob',
    }),
  downloadQrBlob: (pnr) =>
    apiRequest(`/tickets/${encodeURIComponent(pnr)}/qr/`, {
      auth: true,
      responseType: 'blob',
    }),
  verifyPass: (pnr) =>
    apiRequest(`/tickets/${encodeURIComponent(pnr)}/verify/`),
};

export const notificationsApi = {
  list: () => apiRequest('/notifications/', { auth: true }),
  unreadCount: () => apiRequest('/notifications/unread-count/', { auth: true }),
  markRead: (id) =>
    apiRequest(`/notifications/${id}/read/`, { method: 'PATCH', auth: true }),
  markAllRead: () =>
    apiRequest('/notifications/read-all/', { method: 'POST', auth: true }),
};
