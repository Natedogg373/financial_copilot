import { useEffect, useState } from 'react'
import { api } from './api'

function formatMoney(value, currency = 'USD') {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    maximumFractionDigits: 2,
  }).format(Number(value))
}

function formatDate(iso) {
  if (!iso) return '—'
  const d = new Date(`${iso}T12:00:00`)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

function statusLabel(status) {
  if (status === 'active') return 'Active'
  if (status === 'cancelled') return 'Likely ended'
  return status
}

function SubscriptionRow({ sub, expanded, onToggle }) {
  return (
    <li className={`sub-row ${sub.status === 'cancelled' ? 'ended' : ''}`}>
      <button type="button" className="sub-row-main" onClick={onToggle}>
        <div className="sub-row-identity">
          <strong>{sub.name}</strong>
          <span className="meta">
            {sub.frequency_label}
            {sub.category ? ` · ${sub.category}` : ''}
            {sub.is_early_detection ? ' · New' : ''}
          </span>
        </div>
        <div className="sub-row-amounts">
          <strong>{formatMoney(sub.last_amount, sub.currency)}</strong>
          <span className="meta">{formatMoney(sub.monthly_cost, sub.currency)}/mo</span>
        </div>
        <div className="sub-row-meta">
          <span className={`sub-status ${sub.status}`}>{statusLabel(sub.status)}</span>
          <span className="meta">
            {sub.status === 'active'
              ? `Next ${formatDate(sub.next_expected_date)}`
              : `Last ${formatDate(sub.last_date)}`}
          </span>
        </div>
        <span className="sub-chevron" aria-hidden>
          {expanded ? '▾' : '▸'}
        </span>
      </button>
      {expanded ? (
        <div className="sub-detail">
          <p className="meta">
            Avg {formatMoney(sub.average_amount, sub.currency)} · {sub.occurrence_count}{' '}
            charges since {formatDate(sub.first_date)} · confidence {sub.confidence}
          </p>
          <ul className="sub-txn-list">
            {[...sub.transactions].reverse().map((txn) => (
              <li key={txn.id}>
                <span>{formatDate(txn.date)}</span>
                <span className="sub-txn-name">{txn.merchant_name || txn.name}</span>
                <span className="align-right">
                  {formatMoney(txn.amount, sub.currency)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </li>
  )
}

export default function SubscriptionsPage({ data, loading, error, onRefresh }) {
  const [filter, setFilter] = useState('active')
  const [expanded, setExpanded] = useState(() => new Set())

  useEffect(() => {
    setExpanded(new Set())
  }, [data])

  const summary = data?.summary
  const all = data?.subscriptions || []
  const visible = all.filter((s) => {
    if (filter === 'active') return s.status === 'active'
    if (filter === 'ended') return s.status === 'cancelled'
    return true
  })

  const toggle = (id) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  return (
    <div className="page subscriptions-page">
      <header className="hero compact">
        <p className="brand">Subscriptions</p>
        <h1>Recurring payments from your linked accounts</h1>
        <p className="lede">
          Detected from charge history — similar amounts on a regular cadence, like
          streaming, utilities, and memberships.
        </p>
        <div className="actions">
          <button
            type="button"
            className="btn ghost"
            onClick={onRefresh}
            disabled={loading}
          >
            {loading ? 'Scanning…' : 'Refresh'}
          </button>
        </div>
      </header>

      {error ? <p className="status err">{error}</p> : null}

      {loading && !data ? (
        <p className="meta">Scanning transactions for recurring charges…</p>
      ) : null}

      {summary ? (
        <section className="section sub-summary">
          <div className="sub-summary-grid">
            <div className="sub-stat highlight">
              <span className="meta">Active monthly</span>
              <strong>{formatMoney(summary.monthly_total)}</strong>
            </div>
            <div className="sub-stat">
              <span className="meta">Active yearly</span>
              <strong>{formatMoney(summary.annual_total)}</strong>
            </div>
            <div className="sub-stat">
              <span className="meta">Active</span>
              <strong>{summary.active_count}</strong>
            </div>
            <div className="sub-stat">
              <span className="meta">Likely ended</span>
              <strong>{summary.cancelled_count}</strong>
            </div>
          </div>
        </section>
      ) : null}

      <section className="section">
        <div className="section-head sub-list-head">
          <div>
            <h2>Your recurring charges</h2>
            <p>Tap a row to see the matching transactions.</p>
          </div>
          <div className="seg" role="tablist" aria-label="Filter subscriptions">
            {[
              { id: 'active', label: 'Active' },
              { id: 'ended', label: 'Ended' },
              { id: 'all', label: 'All' },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                role="tab"
                aria-selected={filter === opt.id}
                className={`seg-btn ${filter === opt.id ? 'active' : ''}`}
                onClick={() => setFilter(opt.id)}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {!loading && visible.length === 0 ? (
          <p className="meta">
            {all.length === 0
              ? 'No recurring payments found yet. Sync more transaction history, then refresh.'
              : filter === 'active'
                ? 'No active subscriptions in this list.'
                : 'Nothing in this filter.'}
          </p>
        ) : (
          <ul className="sub-list">
            {visible.map((sub) => (
              <SubscriptionRow
                key={sub.id}
                sub={sub}
                expanded={expanded.has(sub.id)}
                onToggle={() => toggle(sub.id)}
              />
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
