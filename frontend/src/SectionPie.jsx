import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'

const COLORS = ['#2c4a3a', '#3d6b52', '#5f8a6c', '#8aaa90', '#b4cbb8', '#6b8f71', '#4a6f58']

function formatMoney(value) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(Number(value))
}

function PieTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  return (
    <div className="pie-tooltip">
      <strong>{row.label}</strong>
      {row.sublabel ? <span>{row.sublabel}</span> : null}
      <span>
        {formatMoney(row.amount)} · {row.percent}%
      </span>
    </div>
  )
}

export default function SectionPie({ section, note }) {
  const slices = section?.slices || []
  const data = slices.map((slice, index) => ({
    ...slice,
    fill: COLORS[index % COLORS.length],
  }))

  return (
    <article className="section-pie">
      <header className="section-pie-head">
        <div>
          <h3>{section.label}</h3>
          {note ? <p>{note}</p> : null}
        </div>
        <strong>{formatMoney(section.total)}</strong>
      </header>
      {section.empty ? (
        <p className="empty nested">Nothing to chart in this section yet.</p>
      ) : (
        <div className="section-pie-body">
          <div className="section-pie-chart" aria-hidden={data.length === 0}>
            {data.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%" minWidth={160} minHeight={160}>
                <PieChart>
                  <Pie
                    data={data}
                    dataKey="amount"
                    nameKey="label"
                    cx="50%"
                    cy="50%"
                    innerRadius={42}
                    outerRadius={72}
                    paddingAngle={1}
                    stroke="rgba(255,255,255,0.85)"
                  >
                    {data.map((entry) => (
                      <Cell key={String(entry.id)} fill={entry.fill} />
                    ))}
                  </Pie>
                  <Tooltip content={<PieTooltip />} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="empty nested">All values are zero or negative.</p>
            )}
          </div>
          <ul className="pie-legend">
            {data.map((slice) => (
              <li key={String(slice.id)}>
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
        </div>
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
