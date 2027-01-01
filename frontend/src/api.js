import { withBase } from './basePath'

const API_ORIGIN = import.meta.env.VITE_API_BASE || ''

export function formatClientError(err) {
  if (err == null) return 'Something went wrong'
  if (typeof err === 'string') return err
  const data = err.data
  if (data && typeof data === 'object') {
    if (data.error) return String(data.error)
    if (data.detail) return String(data.detail)
    if (data.warning) return String(data.warning)
  }
  if (err.display_message) return String(err.display_message)
  if (err.error_message) return String(err.error_message)
  if (err.error_code) {
    const code = String(err.error_code).replaceAll('_', ' ')
    return err.error_message ? String(err.error_message) : `Plaid error: ${code}`
  }
  if (err.message && err.message !== '[object Object]') return err.message
  if (err.status) return `Request failed (${err.status})`
  try {
    const encoded = JSON.stringify(err)
    if (encoded && encoded !== '{}' && encoded !== 'null') return encoded
  } catch {
    /* ignore */
  }
  return String(err)
}

async function parseResponseBody(res) {
  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    return res.json().catch(() => ({}))
  }
  const text = await res.text().catch(() => '')
  const looksHtml = /<html|<!doctype/i.test(text)
  const fallback = `Request failed (${res.status} ${res.statusText || 'error'})`
  if (looksHtml || !text.trim()) return { error: fallback }
  return { error: text.slice(0, 280) }
}

async function request(path, options = {}) {
  const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData
  const headers = { ...(options.headers || {}) }
  if (!isForm && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  const res = await fetch(`${API_ORIGIN}${withBase(path)}`, {
    ...options,
    credentials: 'same-origin',
    headers,
  })
  const data = await parseResponseBody(res)
  if (!res.ok) {
    const err = new Error(data.error || data.detail || res.statusText || `Request failed (${res.status})`)
    err.status = res.status
    err.data = data
    throw err
  }
  return data
}

export const api = {
  health: () => request('/api/health'),
  createLinkToken: ({ itemId, accountSelection } = {}) =>
    request('/api/plaid/link-token', {
      method: 'POST',
      body: JSON.stringify(
        itemId
          ? { item_id: itemId, account_selection: !!accountSelection }
          : {},
      ),
    }),
  exchangeToken: (public_token, metadata, { confirmNewItem } = {}) =>
    request('/api/plaid/exchange', {
      method: 'POST',
      body: JSON.stringify({
        public_token,
        metadata,
        confirm_new_item: !!confirmNewItem,
      }),
    }),
  completeReconnect: (itemId) =>
    request(`/api/plaid/items/${itemId}/reconnect`, { method: 'POST' }),
  listItems: () => request('/api/plaid/items'),
  disconnectItem: (itemId, { purge } = {}) =>
    request(`/api/plaid/items/${itemId}${purge ? '?purge=true' : ''}`, {
      method: 'DELETE',
    }),
  listAccounts: () => request('/api/accounts'),
  patchAccount: (id, body) =>
    request(`/api/accounts/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  homeOverview: () => request('/api/home/overview'),
  listIlliquid: () => request('/api/illiquid'),
  createIlliquidAsset: (body) =>
    request('/api/illiquid/assets', { method: 'POST', body: JSON.stringify(body) }),
  updateIlliquidAsset: (id, body) =>
    request(`/api/illiquid/assets/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteIlliquidAsset: (id) => request(`/api/illiquid/assets/${id}`, { method: 'DELETE' }),
  upsertIlliquidValuation: (assetId, body) =>
    request(`/api/illiquid/assets/${assetId}/valuations`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  createIlliquidLot: (assetId, body) =>
    request(`/api/illiquid/assets/${assetId}/lots`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deleteIlliquidLot: (id) => request(`/api/illiquid/lots/${id}`, { method: 'DELETE' }),
  createEquityGrant: (assetId, body) =>
    request(`/api/illiquid/assets/${assetId}/grants`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deleteEquityGrant: (id) => request(`/api/illiquid/grants/${id}`, { method: 'DELETE' }),
  listTransactions: (limit = 25) => request(`/api/transactions?limit=${limit}`),
  netWorth: () => request('/api/mart/net-worth'),
  spending: () => request('/api/mart/spending'),
  syncItem: (itemId) => request(`/api/sync/${itemId}`, { method: 'POST' }),
  syncAll: () => request('/api/sync/all', { method: 'POST' }),
  forecastChart: ({ mode = 'spend', horizonYears = 5, historyMonths = 24 } = {}) =>
    request(
      `/api/forecast/chart?mode=${encodeURIComponent(mode)}&horizon_years=${horizonYears}&history_months=${historyMonths}`,
    ),
  forecastAssumptions: () => request('/api/forecast/assumptions'),
  updateAssumption: (body) =>
    request('/api/forecast/assumptions', { method: 'PUT', body: JSON.stringify(body) }),
  forecastRetirement: () => request('/api/forecast/retirement'),
  updateRetirement: (body) =>
    request('/api/forecast/retirement', { method: 'PUT', body: JSON.stringify(body) }),
  listInsertions: () => request('/api/forecast/insertions'),
  createInsertion: (body) =>
    request('/api/forecast/insertions', { method: 'POST', body: JSON.stringify(body) }),
  deleteInsertion: (id) => request(`/api/forecast/insertions/${id}`, { method: 'DELETE' }),
  cardsSpendProfile: (months = 3) =>
    request(`/api/cards/spend-profile?months=${months}`),
  cardsWalletSuggestions: () => request('/api/cards/wallet-suggestions'),
  listRecurring: () => request('/api/recurring'),
  budgetMonthly: (yearMonth) =>
    request(
      yearMonth
        ? `/api/budget/monthly?year_month=${encodeURIComponent(yearMonth)}`
        : '/api/budget/monthly',
    ),
  updateBudgetGoal: (body) =>
    request('/api/budget/goals', { method: 'PUT', body: JSON.stringify(body) }),
  recategorizeBudget: (body) =>
    request('/api/budget/recategorize', { method: 'POST', body: JSON.stringify(body) }),
  taxOverview: () => request('/api/tax/overview'),
  taxYear: (year) => request(`/api/tax/years/${year}`),
  updateTaxDocument: (id, body) =>
    request(`/api/tax/documents/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  uploadTaxDocumentFile: (id, file) => {
    const form = new FormData()
    form.append('file', file)
    return request(`/api/tax/documents/${id}/file`, {
      method: 'PUT',
      headers: {},
      body: form,
    })
  },
  taxDocumentFileUrl: (id) => `${API_ORIGIN}${withBase(`/api/tax/documents/${id}/file`)}`,
}
