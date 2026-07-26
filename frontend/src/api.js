const API_BASE = import.meta.env.VITE_API_BASE || ''

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const err = new Error(data.error || data.detail || res.statusText)
    err.status = res.status
    err.data = data
    throw err
  }
  return data
}

export const api = {
  health: () => request('/api/health'),
  createLinkToken: () => request('/api/plaid/link-token', { method: 'POST' }),
  exchangeToken: (public_token, metadata) =>
    request('/api/plaid/exchange', {
      method: 'POST',
      body: JSON.stringify({ public_token, metadata }),
    }),
  listItems: () => request('/api/plaid/items'),
  disconnectItem: (itemId) =>
    request(`/api/plaid/items/${itemId}`, { method: 'DELETE' }),
  listAccounts: () => request('/api/accounts'),
  listTransactions: (limit = 25) => request(`/api/transactions?limit=${limit}`),
  netWorth: () => request('/api/mart/net-worth'),
  spending: () => request('/api/mart/spending'),
  syncItem: (itemId) => request(`/api/sync/${itemId}`, { method: 'POST' }),
  syncAll: () => request('/api/sync/all', { method: 'POST' }),
}
