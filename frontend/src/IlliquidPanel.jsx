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
  const [adding, setAdding] = useState(false)
  const [form, setForm] = useState(EMPTY_ASSET)
  const [busy, setBusy] = useState(false)
  const [lotDrafts, setLotDrafts] = useState({})
  const [grantDrafts, setGrantDrafts] = useState({})
  const [valueDrafts, setValueDrafts] = useState({})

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
    <section className="home-panel illiquid-panel">
      <div className="panel-head">
        <h2>Illiquid</h2>
        <p>
          Held shares at FMV and other manual marks. Unexercised options are tracked for
          expiration only and count as $0.
        </p>
      </div>
      {data?.warnings?.length > 0 && (
        <ul className="illiquid-warnings">
          {data.warnings.map((warning) => (
            <li key={`${warning.asset}-${warning.grant_code}-${warning.expiration_date}`}>
              {warning.message}
            </li>
          ))}
        </ul>
      )}
      <div className="illiquid-total-row">
        <span>Counted in net worth</span>
        <strong>{formatMoney(data?.total)}</strong>
      </div>
      {assets.length === 0 ? (
        <p className="empty">No illiquid assets yet — add private shares or a home value.</p>
      ) : (
        <ul className="illiquid-assets">
          {assets.map((asset) => {
            const valueDraft = valueDrafts[asset.id] || {
              as_of_date: asset.as_of || todayIso(),
              price_per_unit: asset.price_per_unit ?? '',
              total_value: asset.total_value_mark ?? '',
            }
            const lotDraft = lotDrafts[asset.id] || { quantity: '', cost_basis: '', acquired_notes: '' }
            const grantDraft = grantDrafts[asset.id] || {
              grant_type: 'ISO',
              grant_code: '',
              total_shares: '',
              vested_shares: '',
              expiration_date: '',
              strike_price: '',
            }
            return (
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
                  <div className="illiquid-asset-actions">
                    <strong>{formatMoney(asset.counted_value)}</strong>
                    <button
                      type="button"
                      className="btn small danger"
                      disabled={busy}
                      onClick={() => {
                        if (window.confirm(`Remove ${asset.name} from illiquid assets?`)) {
                          run(() => api.deleteIlliquidAsset(asset.id))
                        }
                      }}
                    >
                      Remove
                    </button>
                  </div>
                </div>

                {asset.kind === 'private_equity' && (
                  <>
                    <p className="panel-label">Held shares</p>
                    {asset.lots?.length ? (
                      <ul className="nested-list compact">
                        {asset.lots.map((lot) => (
                          <li key={lot.id}>
                            <span>
                              {lot.quantity} shares
                              {lot.cost_basis != null ? ` · basis ${formatMoney(lot.cost_basis)}` : ''}
                              {lot.acquired_notes ? ` · ${lot.acquired_notes}` : ''}
                              {lot.status === 'no_fmv' ? ' · needs FMV' : ''}
                            </span>
                            <button
                              type="button"
                              className="btn small"
                              disabled={busy}
                              onClick={() => run(() => api.deleteIlliquidLot(lot.id))}
                            >
                              Delete
                            </button>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="empty nested">No held lots yet — unexercised grants do not count.</p>
                    )}
                    <form
                      className="illiquid-inline-form"
                      onSubmit={(event) => {
                        event.preventDefault()
                        run(() =>
                          api.createIlliquidLot(asset.id, {
                            quantity: Number(lotDraft.quantity),
                            cost_basis: lotDraft.cost_basis === '' ? null : Number(lotDraft.cost_basis),
                            acquired_notes: lotDraft.acquired_notes || undefined,
                          }),
                        )
                        setLotDrafts((prev) => ({ ...prev, [asset.id]: { quantity: '', cost_basis: '', acquired_notes: '' } }))
                      }}
                    >
                      <label>
                        Shares
                        <input
                          type="number"
                          min="0"
                          step="any"
                          value={lotDraft.quantity}
                          onChange={(e) =>
                            setLotDrafts((prev) => ({
                              ...prev,
                              [asset.id]: { ...lotDraft, quantity: e.target.value },
                            }))
                          }
                          required
                        />
                      </label>
                      <label>
                        Cost basis
                        <input
                          type="number"
                          min="0"
                          step="any"
                          value={lotDraft.cost_basis}
                          onChange={(e) =>
                            setLotDrafts((prev) => ({
                              ...prev,
                              [asset.id]: { ...lotDraft, cost_basis: e.target.value },
                            }))
                          }
                        />
                      </label>
                      <button type="submit" className="btn small" disabled={busy}>
                        Add lot
                      </button>
                    </form>
                  </>
                )}

                <form
                  className="illiquid-inline-form"
                  onSubmit={(event) => {
                    event.preventDefault()
                    const body = { as_of_date: valueDraft.as_of_date || todayIso() }
                    if (asset.kind === 'private_equity') {
                      body.price_per_unit =
                        valueDraft.price_per_unit === '' ? null : Number(valueDraft.price_per_unit)
                    } else {
                      body.total_value =
                        valueDraft.total_value === '' ? null : Number(valueDraft.total_value)
                    }
                    run(() => api.upsertIlliquidValuation(asset.id, body))
                  }}
                >
                  <label>
                    As of
                    <input
                      type="date"
                      value={valueDraft.as_of_date}
                      onChange={(e) =>
                        setValueDrafts((prev) => ({
                          ...prev,
                          [asset.id]: { ...valueDraft, as_of_date: e.target.value },
                        }))
                      }
                    />
                  </label>
                  {asset.kind === 'private_equity' ? (
                    <label>
                      FMV / share
                      <input
                        type="number"
                        min="0"
                        step="any"
                        value={valueDraft.price_per_unit}
                        onChange={(e) =>
                          setValueDrafts((prev) => ({
                            ...prev,
                            [asset.id]: { ...valueDraft, price_per_unit: e.target.value },
                          }))
                        }
                      />
                    </label>
                  ) : (
                    <label>
                      Total value
                      <input
                        type="number"
                        min="0"
                        step="any"
                        value={valueDraft.total_value}
                        onChange={(e) =>
                          setValueDrafts((prev) => ({
                            ...prev,
                            [asset.id]: { ...valueDraft, total_value: e.target.value },
                          }))
                        }
                      />
                    </label>
                  )}
                  <button type="submit" className="btn small" disabled={busy}>
                    Save mark
                  </button>
                </form>

                {asset.kind === 'private_equity' && (
                  <>
                    <p className="panel-label">Option grants (reference, $0)</p>
                    {asset.grants?.length ? (
                      <ul className="nested-list compact">
                        {asset.grants.map((grant) => (
                          <li key={grant.id} className={grant.expiring_soon ? 'grant-warn' : ''}>
                            <span>
                              {grant.grant_type} {grant.grant_code || ''}
                              {grant.vested_unexercised
                                ? ` · ${grant.vested_unexercised} vested unexercised`
                                : ''}
                              {grant.expiration_date ? ` · exp ${grant.expiration_date}` : ''}
                            </span>
                            <button
                              type="button"
                              className="btn small"
                              disabled={busy}
                              onClick={() => run(() => api.deleteEquityGrant(grant.id))}
                            >
                              Delete
                            </button>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="empty nested">No grants tracked.</p>
                    )}
                    <form
                      className="illiquid-inline-form"
                      onSubmit={(event) => {
                        event.preventDefault()
                        run(() =>
                          api.createEquityGrant(asset.id, {
                            grant_type: grantDraft.grant_type,
                            grant_code: grantDraft.grant_code || undefined,
                            total_shares:
                              grantDraft.total_shares === '' ? null : Number(grantDraft.total_shares),
                            vested_shares:
                              grantDraft.vested_shares === '' ? null : Number(grantDraft.vested_shares),
                            strike_price:
                              grantDraft.strike_price === '' ? null : Number(grantDraft.strike_price),
                            expiration_date: grantDraft.expiration_date || undefined,
                          }),
                        )
                        setGrantDrafts((prev) => ({
                          ...prev,
                          [asset.id]: {
                            grant_type: 'ISO',
                            grant_code: '',
                            total_shares: '',
                            vested_shares: '',
                            expiration_date: '',
                            strike_price: '',
                          },
                        }))
                      }}
                    >
                      <label>
                        Type
                        <select
                          value={grantDraft.grant_type}
                          onChange={(e) =>
                            setGrantDrafts((prev) => ({
                              ...prev,
                              [asset.id]: { ...grantDraft, grant_type: e.target.value },
                            }))
                          }
                        >
                          <option value="ISO">ISO</option>
                          <option value="NSO">NSO</option>
                          <option value="RSU">RSU</option>
                          <option value="OTHER">Other</option>
                        </select>
                      </label>
                      <label>
                        Code
                        <input
                          value={grantDraft.grant_code}
                          onChange={(e) =>
                            setGrantDrafts((prev) => ({
                              ...prev,
                              [asset.id]: { ...grantDraft, grant_code: e.target.value },
                            }))
                          }
                        />
                      </label>
                      <label>
                        Expires
                        <input
                          type="date"
                          value={grantDraft.expiration_date}
                          onChange={(e) =>
                            setGrantDrafts((prev) => ({
                              ...prev,
                              [asset.id]: { ...grantDraft, expiration_date: e.target.value },
                            }))
                          }
                        />
                      </label>
                      <button type="submit" className="btn small" disabled={busy}>
                        Add grant
                      </button>
                    </form>
                  </>
                )}
              </li>
            )
          })}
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
        <button type="button" className="btn" onClick={() => setAdding(true)}>
          Add illiquid asset
        </button>
      )}
    </section>
  )
}
