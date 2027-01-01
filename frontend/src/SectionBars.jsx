import { useState } from 'react'

const ASSET_COLORS = ['#2c4a3a', '#3d6b52', '#5f8a6c', '#8aaa90', '#6b8f71', '#4a6f58']
const LIABILITY_COLORS = ['#c45c4a', '#a34b3d', '#d47a6c', '#8c3f35', '#e09a90']

function formatMoney(value, digits = 0) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: digits,
  }).format(Number(value))
}

function formatQty(value) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  const n = Number(value)
  const digits = Number.isInteger(n) ? 0 : Math.min(4, (String(n).split('.')[1] || '').length)
  return n.toLocaleString('en-US', { maximumFractionDigits: digits })
}

function holdingLabel(holding) {
  if (holding.ticker && holding.name) return `${holding.ticker} · ${holding.name}`
  return holding.ticker || holding.name || 'Holding'
}

function BarTooltip({ row }) {
  if (!row) return null
  return (
    <div className="hbar-tooltip" role="tooltip">
      <strong>{row.label}</strong>
      {row.sublabel ? <span>{row.sublabel}</span> : null}
      <span>
        {formatMoney(row.amount)} · {row.percent}%
      </span>
    </div>
  )
}

export default function SectionBars({ section, note, tone = 'asset' }) {
  const [hoverId, setHoverId] = useState(null)
  const [openIds, setOpenIds] = useState(() => new Set())
  const colors = tone === 'liability' ? LIABILITY_COLORS : ASSET_COLORS
  const slices = [...(section?.slices || [])]
    .sort((a, b) => Number(b.amount) - Number(a.amount))
    .map((slice, index) => ({
      ...slice,
      fill: colors[index % colors.length],
    }))
  const maxAmount = Math.max(0, ...slices.map((slice) => Number(slice.amount) || 0))

  const toggleHoldings = (id) => {
    setOpenIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  return (
    <article className={`section-bars${tone === 'liability' ? ' is-liability' : ''}`}>
      <header className="section-bars-head">
        <div>
          <h3>{section.label}</h3>
          {note ? <p>{note}</p> : null}
        </div>
        <strong>{formatMoney(section.total)}</strong>
      </header>
      {section.empty ? (
        <p className="empty nested">Nothing to chart in this section yet.</p>
      ) : slices.length === 0 ? (
        <p className="empty nested">All values are zero or negative.</p>
      ) : (
        <>
          <ul className="hbar-list">
            {slices.map((slice) => {
              const width = maxAmount > 0 ? (Number(slice.amount) / maxAmount) * 100 : 0
              const hovered = hoverId === slice.id
              const hasHoldings = Array.isArray(slice.holdings)
              const holdingsOpen = openIds.has(slice.id)
              return (
                <li
                  key={String(slice.id)}
                  className={`hbar-item${hovered ? ' is-hover' : ''}${holdingsOpen ? ' is-open' : ''}`}
                  onMouseEnter={() => setHoverId(slice.id)}
                  onMouseLeave={() => setHoverId((prev) => (prev === slice.id ? null : prev))}
                  onFocus={() => setHoverId(slice.id)}
                  onBlur={(event) => {
                    if (!event.currentTarget.contains(event.relatedTarget)) {
                      setHoverId((prev) => (prev === slice.id ? null : prev))
                    }
                  }}
                >
                  <div className="hbar-meta">
                    <span className="hbar-copy">
                      <strong>{slice.label}</strong>
                      {slice.sublabel ? <span className="meta">{slice.sublabel}</span> : null}
                    </span>
                    <span className="hbar-amt">
                      <strong>{formatMoney(slice.amount)}</strong>
                      <span className="meta">{slice.percent}%</span>
                    </span>
                  </div>
                  <div className="hbar-track-wrap">
                    <div className="hbar-track" aria-hidden="true">
                      <div
                        className="hbar-fill"
                        style={{ width: `${Math.max(width, 1.5)}%`, background: slice.fill }}
                      />
                    </div>
                    {hovered ? <BarTooltip row={slice} /> : null}
                  </div>
                  {hasHoldings ? (
                    <button
                      type="button"
                      className="hbar-holdings-toggle"
                      aria-expanded={holdingsOpen}
                      onClick={() => toggleHoldings(slice.id)}
                    >
                      {holdingsOpen ? 'Hide holdings' : 'Show holdings'}
                    </button>
                  ) : null}
                  {hasHoldings && holdingsOpen ? (
                    slice.holdings.length === 0 ? (
                      <p className="empty nested">No holdings synced for this account.</p>
                    ) : (
                      <ul className="holding-list">
                        {slice.holdings.map((holding) => (
                          <li key={String(holding.id)}>
                            <span className="holding-copy">
                              <strong>{holdingLabel(holding)}</strong>
                              <span className="meta">
                                {formatQty(holding.quantity)}
                                {holding.quantity != null ? ' sh' : ''}
                              </span>
                            </span>
                            <span className="holding-amt">
                              <strong>{formatMoney(holding.value, 2)}</strong>
                              <span className="meta">{holding.percent}%</span>
                            </span>
                          </li>
                        ))}
                      </ul>
                    )
                  ) : null}
                </li>
              )
            })}
          </ul>
          <details className="hbar-legend">
            <summary>Account details</summary>
            <ul>
              {slices.map((slice) => (
                <li key={`legend-${slice.id}`}>
                  <span className="pie-swatch" style={{ background: slice.fill }} />
                  <span className="pie-legend-copy">
                    <strong>{slice.label}</strong>
                    {slice.sublabel ? <span className="meta">{slice.sublabel}</span> : null}
                  </span>
                  <span className="pie-legend-amt">
                    <strong>{formatMoney(slice.amount)}</strong>
                    <span className="meta">{slice.percent}%</span>
                  </span>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
      {section.has_negatives && section.negatives?.length > 0 ? (
        <p className="pie-negative-note">
          Negative balances are listed separately and reduce the section total:{' '}
          {section.negatives
            .map((row) => `${row.label} (${formatMoney(row.amount)})`)
            .join(', ')}
          .
        </p>
      ) : null}
    </article>
  )
}
