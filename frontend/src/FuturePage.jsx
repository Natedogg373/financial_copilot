import { Fragment, useCallback, useEffect, useState } from 'react'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from './api'

function formatMoney(value) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(Number(value))
}

function formatPct(value) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return `${(Number(value) * 100).toFixed(1)}%`
}

function NetWorthLegend({ nwPlan }) {
  const items = [
    { key: 'cash', label: 'Cash' },
    { key: 'brokerage', label: 'Taxable brokerage' },
    { key: 'retirement', label: 'Retirement' },
    {
      key: 'illiquid',
      label: nwPlan?.illiquid_held_at_mark ? 'Illiquid (held at latest mark)' : 'Illiquid',
    },
    {
      key: 'liabilities',
      label: nwPlan?.liabilities_held_at_balance
        ? 'Liabilities (held at current balance)'
        : 'Liabilities',
    },
    { key: 'net_worth', label: 'Net worth' },
  ]
  return (
    <details className="nw-legend">
      <summary>Components</summary>
      <ul>
        {items.map((item) => (
          <li key={item.key}>
            <span className="nw-swatch" style={{ background: NW_COLORS[item.key] }} />
            {item.label}
          </li>
        ))}
      </ul>
    </details>
  )
}

function NetWorthTooltip({ active, payload, label, illiquidHeld, liabilitiesHeld }) {
  if (!active || !payload?.length) return null
  const row =
    payload.find((entry) => entry?.payload?.net_worth != null)?.payload ||
    payload[0]?.payload ||
    {}
  return (
    <div className="nw-tooltip">
      <strong>{label}</strong>
      {row.is_start ? <span className="meta">Starting point (matches Home today)</span> : null}
      <ul>
        {NW_STACK.map((item) => (
          <li key={item.key}>
            <span>
              {item.label}
              {item.key === 'illiquid' && illiquidHeld ? ' (held at latest mark)' : ''}
            </span>
            <span>{formatMoney(row[item.key])}</span>
          </li>
        ))}
        <li>
          <span>
            Liabilities
            {liabilitiesHeld ? ' (held at current balance)' : ''}
          </span>
          <span>−{formatMoney(row.liabilities)}</span>
        </li>
        <li className="nw-tooltip-total">
          <span>Net worth</span>
          <span>{formatMoney(row.net_worth ?? row.forecast)}</span>
        </li>
      </ul>
    </div>
  )
}

const MODES = [
  { id: 'spend', label: 'Spend' },
  { id: 'income', label: 'Income' },
  { id: 'liquid', label: 'Liquid' },
  { id: 'retirement', label: 'Retirement' },
  { id: 'net_worth', label: 'Net worth' },
]

const NW_COLORS = {
  cash: '#2c4a3a',
  brokerage: '#3d6b52',
  retirement: '#5f8a6c',
  illiquid: '#8aaa90',
  liabilities: '#c45c4a',
  net_worth: '#1c2a24',
}

const NW_STACK = [
  { key: 'cash', label: 'Cash' },
  { key: 'brokerage', label: 'Taxable brokerage' },
  { key: 'retirement', label: 'Retirement' },
  { key: 'illiquid', label: 'Illiquid' },
]

const HORIZONS = [1, 3, 5, 10]

const MONTH_LABELS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function InsertionModal({ open, onClose, onSaved }) {
  const [form, setForm] = useState({
    name: '',
    flow_type: 'spend',
    amount: '',
    amount_mode: 'monthly_delta',
    start_date: '',
    end_date: '',
    notes: '',
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  if (!open) return null

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await api.createInsertion({
        ...form,
        amount: Number(form.amount),
        end_date: form.end_date || null,
        label: form.name,
        category_key: `custom:${form.name}`.toLowerCase().replace(/\s+/g, '_'),
      })
      onSaved?.()
      onClose?.()
      setForm({
        name: '',
        flow_type: 'spend',
        amount: '',
        amount_mode: 'monthly_delta',
        start_date: '',
        end_date: '',
        notes: '',
      })
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h3>Add future change</h3>
        <p className="modal-lede">
          Step-up income, new rent, a car loan payment — date-bounded changes on top of the baseline.
        </p>
        <form onSubmit={submit} className="modal-form">
          <label>
            Name
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Promotion / Higher rent / Car loan"
            />
          </label>
          <label>
            Type
            <select
              value={form.flow_type}
              onChange={(e) => setForm({ ...form, flow_type: e.target.value })}
            >
              <option value="spend">Expense / outflow</option>
              <option value="income">Income / inflow</option>
              <option value="contribution">Retirement contribution</option>
            </select>
          </label>
          <label>
            Amount (monthly unless one-time)
            <input
              required
              type="number"
              step="0.01"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: e.target.value })}
            />
          </label>
          <label>
            Mode
            <select
              value={form.amount_mode}
              onChange={(e) => setForm({ ...form, amount_mode: e.target.value })}
            >
              <option value="monthly_delta">Monthly while active</option>
              <option value="one_time">One-time in start month</option>
            </select>
          </label>
          <label>
            Start date
            <input
              required
              type="date"
              value={form.start_date}
              onChange={(e) => setForm({ ...form, start_date: e.target.value })}
            />
          </label>
          <label>
            End date (optional)
            <input
              type="date"
              value={form.end_date}
              onChange={(e) => setForm({ ...form, end_date: e.target.value })}
            />
          </label>
          <label>
            Notes
            <textarea
              rows={2}
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
            />
          </label>
          {error && <p className="status err">{error}</p>}
          <div className="modal-actions">
            <button type="button" className="btn ghost" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn primary" disabled={saving}>
              {saving ? 'Saving…' : 'Save'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function FuturePage() {
  const [mode, setMode] = useState('spend')
  const [horizonYears, setHorizonYears] = useState(5)
  const [chart, setChart] = useState(null)
  const [assumptions, setAssumptions] = useState([])
  const [retirementPlan, setRetirementPlan] = useState(null)
  const [retirementOpen, setRetirementOpen] = useState(true)
  const [nwPlanOpen, setNwPlanOpen] = useState(true)
  const [insertions, setInsertions] = useState([])
  const [expanded, setExpanded] = useState(() => new Set())
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [modalOpen, setModalOpen] = useState(false)
  const [savingKey, setSavingKey] = useState(null)
  const [savingRetirement, setSavingRetirement] = useState(false)

  const refresh = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [chartRes, assumptionsRes, retirementRes, insertionsRes] = await Promise.all([
        api.forecastChart({ mode, horizonYears }),
        api.forecastAssumptions(),
        api.forecastRetirement(),
        api.listInsertions(),
      ])
      setChart(chartRes)
      setAssumptions(assumptionsRes.assumptions || [])
      setRetirementPlan(retirementRes.retirement || null)
      setInsertions(insertionsRes.insertions || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [mode, horizonYears])

  useEffect(() => {
    refresh()
  }, [refresh])

  const chartData = (chart?.points || []).map((p) => ({
    year_month: p.year_month,
    actual: p.actual,
    forecast: p.forecast,
    cash: p.cash,
    brokerage: p.brokerage,
    retirement: p.retirement,
    illiquid: p.illiquid,
    liabilities: p.liabilities,
    net_worth: p.net_worth ?? p.forecast,
    is_start: p.is_start,
  }))
  const nwPlan = chart?.net_worth_plan
  const cashflowAssumptions = assumptions.filter((row) => !String(row.category_key).startsWith('nw:'))

  const toggleSeasonality = (key) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  const saveTrend = async (row, value) => {
    setSavingKey(row.category_key)
    try {
      const parsed = value === '' ? null : Number(value) / 100
      await api.updateAssumption({
        category_key: row.category_key,
        label: row.label,
        flow_type: row.flow_type,
        trend_annual_override: parsed,
      })
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingKey(null)
    }
  }

  const saveTrailing = async (row, value) => {
    setSavingKey(row.category_key)
    try {
      const parsed = value === '' ? null : Number(value)
      await api.updateAssumption({
        category_key: row.category_key,
        label: row.label,
        flow_type: row.flow_type,
        trailing_avg_override: parsed,
      })
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingKey(null)
    }
  }

  const saveSeasonMonth = async (row, monthNum, value) => {
    setSavingKey(row.category_key)
    try {
      const next = { ...(row.seasonality || {}) }
      next[String(monthNum)] = Number(value)
      await api.updateAssumption({
        category_key: row.category_key,
        label: row.label,
        flow_type: row.flow_type,
        seasonality_override: next,
      })
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingKey(null)
    }
  }

  const saveNetWorthGrowth = async (key, current, value) => {
    setSavingKey(key)
    try {
      const parsed = value === '' ? null : Number(value) / 100
      if (parsed != null && Number.isNaN(parsed)) return
      if (parsed != null && parsed === Number(current)) return
      const labels = {
        'nw:brokerage': 'Brokerage growth',
        'nw:illiquid': 'Illiquid growth',
        'nw:liabilities': 'Liability growth',
      }
      await api.updateAssumption({
        category_key: key,
        label: labels[key] || key,
        flow_type: 'growth',
        trend_annual_override: parsed,
      })
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingKey(null)
    }
  }

  const saveRetirement = async (patch) => {
    setSavingRetirement(true)
    try {
      const res = await api.updateRetirement(patch)
      setRetirementPlan(res.retirement || null)
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingRetirement(false)
    }
  }

  const removeInsertion = async (id) => {
    try {
      await api.deleteInsertion(id)
      await refresh()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="future-page">
      <header className="future-hero">
        <h1>Financial future</h1>
        <p className="lede">
          {mode === 'net_worth'
            ? 'Projected net worth from today’s Home buckets. Hover the stack for a component breakdown; edit growth below if a default does not fit.'
            : 'Trailing baseline from bank history (card payments count as spend), with category mix from your card-era detail. Edit any category amount to override.'}
        </p>
        <div className="actions">
          <button type="button" className="btn primary" onClick={() => setModalOpen(true)}>
            Add future change
          </button>
          <button type="button" className="btn ghost" onClick={refresh} disabled={loading}>
            Refresh
          </button>
        </div>
        {error && <p className="status err">{error}</p>}
      </header>

      <section className="section chart-section">
        <div className="chart-controls">
          <div className="seg">
            {MODES.map((m) => (
              <button
                key={m.id}
                type="button"
                className={`seg-btn ${mode === m.id ? 'active' : ''}`}
                onClick={() => setMode(m.id)}
              >
                {m.label}
              </button>
            ))}
          </div>
          <div className="seg">
            {HORIZONS.map((y) => (
              <button
                key={y}
                type="button"
                className={`seg-btn ${horizonYears === y ? 'active' : ''}`}
                onClick={() => setHorizonYears(y)}
              >
                {y}y
              </button>
            ))}
          </div>
        </div>
        {chart && (mode === 'spend' || mode === 'income') && (
          <p className="chart-baseline">
            Baseline (sum of categories):{' '}
            <strong>
              {formatMoney(
                mode === 'spend' ? chart.baseline_monthly_spend : chart.baseline_monthly_income,
              )}
              /mo
            </strong>
            <span className="meta">
              {mode === 'spend' ? (
                <>
                  {' '}
                  — totals since {chart.coverage_start || 'history'}; category mix from{' '}
                  {chart.split_start || 'card detail'}
                </>
              ) : (
                <> — since {chart.coverage_start || 'history'}</>
              )}
              ; incomplete current month excluded
            </span>
          </p>
        )}
        {chart && (mode === 'liquid' || mode === 'retirement') && (
          <p className="chart-baseline">
            Starting {mode}:{' '}
            <strong>
              {formatMoney(mode === 'liquid' ? chart.starting_liquid : chart.starting_retirement)}
            </strong>
            <span className="meta">
              {' '}
              — history reconstructed from account activity; forecast = income − spend
              {mode === 'liquid'
                ? ' (brokerage grows with market assumption; checking→Robinhood is net 0)'
                : ` (+ ${(
                    (chart.retirement_plan?.growth_annual ?? 0.09) * 100
                  ).toFixed(0)}%/yr growth${
                    chart.retirement_plan?.monthly_contribution
                      ? `, $${Math.round(chart.retirement_plan.monthly_contribution)}/mo contrib`
                      : ''
                  })`}
            </span>
          </p>
        )}
        {chart && mode === 'net_worth' && (
          <p className="chart-baseline">
            Starting net worth:{' '}
            <strong>{formatMoney(chart.starting_net_worth)}</strong>
            <span className="meta">
              {' '}
              — same as Home today (cash + brokerage + retirement + illiquid − liabilities)
              {nwPlan?.illiquid_held_at_mark
                ? '; illiquid held flat at latest mark'
                : ''}
              {nwPlan?.liabilities_held_at_balance
                ? '; liabilities held at current balance'
                : ''}
            </span>
          </p>
        )}
        <div className="chart-wrap">
          {loading && !chart ? (
            <p className="empty">Loading forecast…</p>
          ) : mode === 'net_worth' ? (
            <ResponsiveContainer width="100%" height={360}>
              <ComposedChart data={chartData} margin={{ top: 8, right: 4, left: 0, bottom: 8 }}>
                <CartesianGrid stroke="rgba(44,74,58,0.1)" />
                <XAxis
                  dataKey="year_month"
                  tick={{ fill: '#5f7368', fontSize: 11 }}
                  minTickGap={24}
                />
                <YAxis
                  width={40}
                  tick={{ fill: '#5f7368', fontSize: 11 }}
                  tickFormatter={(v) =>
                    new Intl.NumberFormat('en-US', {
                      notation: 'compact',
                      maximumFractionDigits: 1,
                    }).format(v)
                  }
                />
                <Tooltip
                  content={
                    <NetWorthTooltip
                      illiquidHeld={!!nwPlan?.illiquid_held_at_mark}
                      liabilitiesHeld={!!nwPlan?.liabilities_held_at_balance}
                    />
                  }
                />
                {NW_STACK.map((item) => (
                  <Area
                    key={item.key}
                    type="monotone"
                    dataKey={item.key}
                    name={
                      item.key === 'illiquid' && nwPlan?.illiquid_held_at_mark
                        ? 'Illiquid (held at mark)'
                        : item.label
                    }
                    stackId="assets"
                    fill={NW_COLORS[item.key]}
                    stroke={NW_COLORS[item.key]}
                    fillOpacity={0.72}
                    strokeWidth={1}
                    legendType="none"
                  />
                ))}
                <Line
                  type="monotone"
                  dataKey="liabilities"
                  name={
                    nwPlan?.liabilities_held_at_balance
                      ? 'Liabilities (held at balance)'
                      : 'Liabilities'
                  }
                  stroke={NW_COLORS.liabilities}
                  strokeDasharray="4 3"
                  dot={false}
                  strokeWidth={1.5}
                  legendType="none"
                />
                <Line
                  type="monotone"
                  dataKey="net_worth"
                  name="Net worth"
                  stroke={NW_COLORS.net_worth}
                  dot={false}
                  strokeWidth={2.4}
                />
                <ReferenceLine
                  y={chart.starting_net_worth}
                  stroke="#1c2a24"
                  strokeDasharray="6 4"
                  strokeWidth={1.75}
                  ifOverflow="hidden"
                  label={{
                    value: 'Today (Home)',
                    position: 'insideBottomLeft',
                    fill: '#1c2a24',
                    fontSize: 11,
                    fontWeight: 600,
                  }}
                />
                <Legend content={<NetWorthLegend nwPlan={nwPlan} />} />
              </ComposedChart>
            </ResponsiveContainer>
          ) : (
            <ResponsiveContainer width="100%" height={360}>
              <LineChart data={chartData} margin={{ top: 8, right: 4, left: 0, bottom: 8 }}>
                <CartesianGrid stroke="rgba(44,74,58,0.1)" />
                <XAxis
                  dataKey="year_month"
                  tick={{ fill: '#5f7368', fontSize: 11 }}
                  minTickGap={28}
                />
                <YAxis
                  width={40}
                  tick={{ fill: '#5f7368', fontSize: 11 }}
                  tickFormatter={(v) =>
                    new Intl.NumberFormat('en-US', {
                      notation: 'compact',
                      maximumFractionDigits: 1,
                    }).format(v)
                  }
                />
                <Tooltip
                  formatter={(value) => formatMoney(value)}
                  contentStyle={{
                    background: '#ffffff',
                    border: '1px solid rgba(44,74,58,0.12)',
                    borderRadius: 8,
                    color: '#1c2a24',
                  }}
                />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="actual"
                  name="Actual"
                  stroke="#3d6b52"
                  dot={false}
                  strokeWidth={2}
                  connectNulls={false}
                />
                <Line
                  type="monotone"
                  dataKey="forecast"
                  name="Forecast"
                  stroke="#7a9e88"
                  dot={false}
                  strokeWidth={2}
                  strokeDasharray="6 4"
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </section>

      <section className="section">
        <button
          type="button"
          className="disclosure-head"
          onClick={() => setNwPlanOpen((o) => !o)}
          aria-expanded={nwPlanOpen}
        >
          <div>
            <h2>Net worth growth</h2>
            <p>
              Component growth used by the net worth forecast
              {nwPlan
                ? ` · brokerage ${(nwPlan.brokerage_growth_annual * 100).toFixed(0)}%, illiquid ${(nwPlan.illiquid_growth_annual * 100).toFixed(0)}%, liabilities ${(nwPlan.liability_growth_annual * 100).toFixed(0)}%`
                : ''}
            </p>
          </div>
          <span className="disclosure-chevron">{nwPlanOpen ? '▾' : '▸'}</span>
        </button>
        {nwPlanOpen && nwPlan && (
          <div className="retirement-plan-grid">
            <label className="field">
              <span>Brokerage growth / yr</span>
              <div className="trend-cell">
                <input
                  type="number"
                  step="0.1"
                  defaultValue={(nwPlan.brokerage_growth_annual * 100).toFixed(1)}
                  key={`nw-brokerage-${nwPlan.brokerage_growth_annual}`}
                  disabled={savingKey === 'nw:brokerage'}
                  onBlur={(e) =>
                    saveNetWorthGrowth('nw:brokerage', nwPlan.brokerage_growth_annual, e.target.value)
                  }
                />
                <span className="rec">
                  default {(nwPlan.brokerage_growth_annual_recommended * 100).toFixed(0)}% (same as
                  retirement / S&amp;P-style)
                </span>
              </div>
            </label>
            <label className="field">
              <span>Illiquid growth / yr</span>
              <div className="trend-cell">
                <input
                  type="number"
                  step="0.1"
                  defaultValue={(nwPlan.illiquid_growth_annual * 100).toFixed(1)}
                  key={`nw-illiquid-${nwPlan.illiquid_growth_annual}`}
                  disabled={savingKey === 'nw:illiquid'}
                  onBlur={(e) =>
                    saveNetWorthGrowth('nw:illiquid', nwPlan.illiquid_growth_annual, e.target.value)
                  }
                />
                <span className="rec">
                  default {(nwPlan.illiquid_growth_annual_recommended * 100).toFixed(0)}% — held at latest
                  mark
                </span>
              </div>
            </label>
            <label className="field">
              <span>Liability growth / yr</span>
              <div className="trend-cell">
                <input
                  type="number"
                  step="0.1"
                  defaultValue={(nwPlan.liability_growth_annual * 100).toFixed(1)}
                  key={`nw-liabilities-${nwPlan.liability_growth_annual}`}
                  disabled={savingKey === 'nw:liabilities'}
                  onBlur={(e) =>
                    saveNetWorthGrowth(
                      'nw:liabilities',
                      nwPlan.liability_growth_annual,
                      e.target.value,
                    )
                  }
                />
                <span className="rec">
                  default {(nwPlan.liability_growth_annual_recommended * 100).toFixed(0)}% — held at
                  current balance
                </span>
              </div>
            </label>
            <p className="meta retirement-hint">
              Cash follows income − spend − contributions. Retirement uses the retirement plan
              below. Illiquid stays at its latest mark unless you set a growth rate.
            </p>
          </div>
        )}
      </section>

      <section className="section">
        <button
          type="button"
          className="disclosure-head"
          onClick={() => setRetirementOpen((o) => !o)}
          aria-expanded={retirementOpen}
        >
          <div>
            <h2>Retirement plan</h2>
            <p>
              Contribution and growth for forward projections
              {retirementPlan
                ? ` · ${formatMoney(retirementPlan.contribution_amount)}/${
                    retirementPlan.contribution_cadence === 'annual' ? 'yr' : 'mo'
                  }, ${(retirementPlan.growth_annual * 100).toFixed(0)}% growth`
                : ''}
            </p>
          </div>
          <span className="disclosure-chevron">{retirementOpen ? '▾' : '▸'}</span>
        </button>
        {retirementOpen && retirementPlan && (
          <div className="retirement-plan-grid">
            <label className="field">
              <span>Contribution</span>
              <input
                type="number"
                step="50"
                min="0"
                defaultValue={Math.round(retirementPlan.contribution_amount)}
                key={`ret-contrib-${retirementPlan.contribution_amount}`}
                disabled={savingRetirement}
                onBlur={(e) => {
                  const v = e.target.value === '' ? 0 : Number(e.target.value)
                  if (v !== Number(retirementPlan.contribution_amount)) {
                    saveRetirement({ contribution_amount: v })
                  }
                }}
              />
            </label>
            <label className="field">
              <span>Cadence</span>
              <select
                value={retirementPlan.contribution_cadence}
                disabled={savingRetirement}
                onChange={(e) => saveRetirement({ contribution_cadence: e.target.value })}
              >
                <option value="monthly">Monthly</option>
                <option value="annual">Annual</option>
              </select>
            </label>
            <label className="field">
              <span>Growth / yr</span>
              <div className="trend-cell">
                <input
                  type="number"
                  step="0.1"
                  defaultValue={(retirementPlan.growth_annual * 100).toFixed(1)}
                  key={`ret-growth-${retirementPlan.growth_annual}`}
                  disabled={savingRetirement}
                  onBlur={(e) => {
                    const pct = Number(e.target.value)
                    const asFrac = pct / 100
                    if (asFrac !== Number(retirementPlan.growth_annual)) {
                      saveRetirement({ growth_annual_override: asFrac })
                    }
                  }}
                />
                <span className="rec">
                  rec {(retirementPlan.growth_annual_recommended * 100).toFixed(0)}% (S&amp;P-style)
                </span>
              </div>
            </label>
            <label className="field checkbox-field">
              <span>Fund from liquid</span>
              <input
                type="checkbox"
                checked={!!retirementPlan.fund_from_liquid}
                disabled={savingRetirement}
                onChange={(e) => saveRetirement({ fund_from_liquid: e.target.checked })}
              />
            </label>
            <p className="meta retirement-hint">
              ≈ {formatMoney(retirementPlan.monthly_contribution)}/mo into retirement
              {retirementPlan.fund_from_liquid ? ' (reduces liquid)' : ' (employer-style, liquid unchanged)'}
              . Dated contribution changes can come later via future insertions.
            </p>
          </div>
        )}
      </section>

      <section className="section">
        <div className="section-head row-between">
          <div>
            <h2>Assumptions</h2>
            <p>
              Spend amounts = bank total × category mix % (from card-era detail). Grey trend is
              recommended — edit any value to override.
            </p>
          </div>
        </div>
        <div className="table-wrap">
          <table className="assumptions-table">
            <thead>
              <tr>
                <th>Category</th>
                <th>Avg / mo</th>
                <th>Mix</th>
                <th>Trend / yr</th>
                <th>Seasonality</th>
              </tr>
            </thead>
            <tbody>
              {cashflowAssumptions.map((row) => {
                const open = expanded.has(row.category_key)
                return (
                  <Fragment key={row.category_key}>
                    <tr>
                      <td>
                        <strong>{row.label}</strong>
                        <span className="meta">{row.flow_type} · {row.category_key}</span>
                      </td>
                      <td>
                        <input
                          className="cell-input"
                          type="number"
                          step="1"
                          defaultValue={Math.round(row.trailing_avg)}
                          key={`${row.category_key}-avg-${row.trailing_avg}`}
                          disabled={savingKey === row.category_key}
                          onBlur={(e) => {
                            const v = e.target.value
                            if (Number(v) !== Math.round(row.trailing_avg)) saveTrailing(row, v)
                          }}
                        />
                      </td>
                      <td className="meta">
                        {row.split_pct != null ? `${(row.split_pct * 100).toFixed(0)}%` : '—'}
                      </td>
                      <td>
                        <div className="trend-cell">
                          <input
                            className="cell-input"
                            type="number"
                            step="0.1"
                            defaultValue={(row.trend_annual * 100).toFixed(1)}
                            key={`${row.category_key}-trend-${row.trend_annual}`}
                            disabled={savingKey === row.category_key}
                            onBlur={(e) => {
                              const v = e.target.value
                              if (Number(v) !== Number((row.trend_annual * 100).toFixed(1))) {
                                saveTrend(row, v)
                              }
                            }}
                          />
                          <span className="rec">
                            rec {formatPct(row.trend_annual_recommended)}
                          </span>
                        </div>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn small"
                          onClick={() => toggleSeasonality(row.category_key)}
                        >
                          {open ? 'Hide months' : 'By month'}
                        </button>
                      </td>
                    </tr>
                    {open && (
                      <tr className="season-row">
                        <td colSpan={5}>
                          <div className="season-grid">
                            {MONTH_LABELS.map((label, idx) => {
                              const m = String(idx + 1)
                              const val = row.seasonality?.[m] ?? 1
                              return (
                                <label key={m} className="season-cell">
                                  <span>{label}</span>
                                  <input
                                    type="number"
                                    step="0.05"
                                    defaultValue={Number(val).toFixed(2)}
                                    key={`${row.category_key}-s-${m}-${val}`}
                                    onBlur={(e) => {
                                      if (Number(e.target.value) !== Number(Number(val).toFixed(2))) {
                                        saveSeasonMonth(row, idx + 1, e.target.value)
                                      }
                                    }}
                                  />
                                </label>
                              )
                            })}
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="section">
        <div className="section-head row-between">
          <div>
            <h2>Your insertions</h2>
            <p>Explicit future changes layered on the baseline.</p>
          </div>
          <button type="button" className="btn primary" onClick={() => setModalOpen(true)}>
            Add insertion
          </button>
        </div>
        {insertions.length === 0 ? (
          <p className="empty">
            None yet — use <button type="button" className="linkish" onClick={() => setModalOpen(true)}>Add insertion</button> for a
            promotion, rent change, loan, etc.
          </p>
        ) : (
          <ul className="list">
            {insertions.map((ins) => (
              <li key={ins.id}>
                <div>
                  <strong>{ins.name}</strong>
                  <span className="meta">
                    {ins.flow_type} · {ins.amount_mode} · {formatMoney(ins.amount)}
                    {' · '}
                    {ins.start_date}
                    {ins.end_date ? ` → ${ins.end_date}` : ' → ongoing'}
                  </span>
                </div>
                <button type="button" className="btn small danger" onClick={() => removeInsertion(ins.id)}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <InsertionModal open={modalOpen} onClose={() => setModalOpen(false)} onSaved={refresh} />
    </div>
  )
}
