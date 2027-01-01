import { useState } from 'react'
import { api } from './api'

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

function formatMoney(value) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 2,
  }).format(Number(value))
}

const EMPTY_ASSET = {
  kind: 'private_equity',
  name: '',
  legal_name: '',
  as_of_date: todayIso(),
  price_per_unit: '',
  total_value: '',
  quantity: '',
  cost_basis: '',
  acquired_notes: '',
}

export default function IlliquidPanel({ data, onChange, onError }) {
  const [open, setOpen] = useState(false)
  const [adding, setAdding] = useState(false)
  const [form, setForm] = useState(EMPTY_ASSET)
  const [busy, setBusy] = useState(false)

  const assets = data?.assets || []
  const kinds = data?.kinds || [
    { id: 'private_equity', label: 'Private equity' },
    { id: 'real_estate', label: 'Real estate' },
    { id: 'other', label: 'Other' },
  ]

  const setField = (key, value) => setForm((prev) => ({ ...prev, [key]: value }))

  const run = async (fn) => {
    setBusy(true)
    try {
      const result = await fn()
      onChange?.(result)
    } catch (err) {
      onError?.(err.message || String(err))
    } finally {
      setBusy(false)
    }
  }

  const handleCreate = async (event) => {
    event.preventDefault()
    const body = {
      kind: form.kind,
      name: form.name,
      legal_name: form.legal_name || undefined,
      as_of_date: form.as_of_date || todayIso(),
    }
    if (form.kind === 'private_equity') {
      if (form.price_per_unit !== '') body.price_per_unit = Number(form.price_per_unit)
      if (form.quantity !== '') body.quantity = Number(form.quantity)
      if (form.cost_basis !== '') body.cost_basis = Number(form.cost_basis)
      if (form.acquired_notes) body.acquired_notes = form.acquired_notes
    } else if (form.total_value !== '') {
      body.total_value = Number(form.total_value)
    }
    await run(() => api.createIlliquidAsset(body))
    setForm({ ...EMPTY_ASSET, as_of_date: todayIso() })
    setAdding(false)
  }

  return (
    <section className={`home-panel illiquid-panel${open ? ' is-open' : ''}`}>
      <button
        type="button"
        className="illiquid-toggle"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
      >
        <span className="illiquid-toggle-copy">
          <span className={`chevron ${open ? 'open' : ''}`} aria-hidden>
            ▸
          </span>
          <span>
            <h2>Illiquid</h2>
            <p>
              Held shares at FMV and other manual marks. Counted in net worth. Details are
              maintained in the database.
            </p>
          </span>
        </span>
        <strong>{formatMoney(data?.total)}</strong>
      </button>
      {open ? (
        <div className="illiquid-body">
          {data?.warnings?.length > 0 && (
            <ul className="illiquid-warnings">
              {data.warnings.map((warning) => (
                <li key={`${warning.asset}-${warning.grant_code}-${warning.expiration_date}`}>
                  {warning.message}
                </li>
              ))}
            </ul>
          )}
          {assets.length === 0 ? (
            <p className="empty">No illiquid assets yet — add private shares or a home value.</p>
          ) : (
            <ul className="illiquid-assets">
              {assets.map((asset) => (
                <li key={asset.id} className="illiquid-asset">
                  <div className="illiquid-asset-head">
                    <div>
                      <strong>{asset.name}</strong>
                      <span className="meta">
                        {asset.kind_label}
                        {asset.as_of ? ` · as of ${asset.as_of}` : ''}
                        {asset.legal_name ? ` · ${asset.legal_name}` : ''}
                      </span>
                    </div>
                    <strong>{formatMoney(asset.counted_value)}</strong>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {adding ? (
            <form className="illiquid-add-form" onSubmit={handleCreate}>
              <label>
                Kind
                <select value={form.kind} onChange={(e) => setField('kind', e.target.value)}>
                  {kinds.map((kind) => (
                    <option key={kind.id} value={kind.id}>
                      {kind.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Name
                <input
                  value={form.name}
                  onChange={(e) => setField('name', e.target.value)}
                  required
                  placeholder={form.kind === 'real_estate' ? 'Primary residence' : 'Company'}
                />
              </label>
              <label>
                As of
                <input
                  type="date"
                  value={form.as_of_date}
                  onChange={(e) => setField('as_of_date', e.target.value)}
                />
              </label>
              {form.kind === 'private_equity' ? (
                <>
                  <label>
                    FMV / share
                    <input
                      type="number"
                      min="0"
                      step="any"
                      value={form.price_per_unit}
                      onChange={(e) => setField('price_per_unit', e.target.value)}
                    />
                  </label>
                  <label>
                    Held shares
                    <input
                      type="number"
                      min="0"
                      step="any"
                      value={form.quantity}
                      onChange={(e) => setField('quantity', e.target.value)}
                    />
                  </label>
                </>
              ) : (
                <label>
                  Total value
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={form.total_value}
                    onChange={(e) => setField('total_value', e.target.value)}
                  />
                </label>
              )}
              <div className="illiquid-form-actions">
                <button type="submit" className="btn small primary" disabled={busy || !form.name}>
                  Save asset
                </button>
                <button
                  type="button"
                  className="btn small"
                  onClick={() => setAdding(false)}
                  disabled={busy}
                >
                  Cancel
                </button>
              </div>
            </form>
          ) : (
            <button type="button" className="btn small" onClick={() => setAdding(true)}>
              Add illiquid asset
            </button>
          )}
        </div>
      ) : null}
    </section>
  )
}
