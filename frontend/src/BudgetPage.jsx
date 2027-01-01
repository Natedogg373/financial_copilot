import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from './api'

const VENDOR_COLORS = [
  '#3d6b52',
  '#5a8f6e',
  '#7a9e88',
  '#2c4a3a',
  '#a3c4b0',
  '#4e7a60',
  '#8fb39c',
  '#6b9080',
]

function formatMoney(value, { compact = false } = {}) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: compact ? 0 : 2,
  }).format(Number(value))
}

function formatMonthLabel(yearMonth) {
  if (!yearMonth) return ''
  const [y, m] = yearMonth.split('-').map(Number)
  const d = new Date(y, m - 1, 1)
  return d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
}

function VendorTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const rows = payload.filter((p) => p.value > 0)
  if (!rows.length) return null
  const total = rows.reduce((sum, p) => sum + Number(p.value || 0), 0)
  return (
    <div className="budget-tooltip">
      {rows.map((p) => (
        <div key={p.dataKey} className="budget-tooltip-row">
          <span
            className="budget-tooltip-swatch"
            style={{ background: p.color || p.fill }}
          />
          <span>{p.name}</span>
          <strong>{formatMoney(p.value)}</strong>
        </div>
      ))}
      <div className="budget-tooltip-total">
        <span>Spent</span>
        <strong>{formatMoney(total)}</strong>
      </div>
    </div>
  )
}

function CategoryBudgetRow({ category, spendCategories, onSaveGoal, onRecategorize }) {
  const [draft, setDraft] = useState(String(Math.round(category.goal)))
  const [saving, setSaving] = useState(false)
  const [openTxns, setOpenTxns] = useState(false)
  const [drafts, setDrafts] = useState({})

  useEffect(() => {
    setDraft(String(Math.round(category.goal)))
  }, [category.goal, category.category_key])

  const vendorKeys = useMemo(
    () => (category.vendors || []).map((v) => v.name),
    [category.vendors],
  )

  const chartData = useMemo(() => {
    const row = { _label: category.label }
    for (const v of category.vendors || []) {
      row[v.name] = v.amount
    }
    if (!vendorKeys.length) {
      row._empty = 0.01
    }
    return [row]
  }, [category, vendorKeys])

  const domainMax = Math.max(category.spent, category.goal, 1) * 1.12

  const save = async () => {
    const trimmed = draft.trim()
    if (trimmed === '') {
      setSaving(true)
      try {
        await onSaveGoal(category.category_key, null)
      } finally {
        setSaving(false)
      }
      return
    }
    const parsed = Number(trimmed)
    if (Number.isNaN(parsed) || parsed < 0) {
      setDraft(String(Math.round(category.goal)))
      return
    }
    if (Math.round(parsed) === Math.round(category.goal)) return
    setSaving(true)
    try {
      await onSaveGoal(category.category_key, parsed)
    } finally {
      setSaving(false)
    }
  }

  const resetDefault = async () => {
    setSaving(true)
    try {
      await onSaveGoal(category.category_key, null)
    } finally {
      setSaving(false)
    }
  }

  const pct =
    category.goal > 0 ? Math.min(999, Math.round((category.spent / category.goal) * 100)) : null

  return (
    <article className={`budget-row ${category.over_budget ? 'over' : ''}`}>
      <div className="budget-row-head">
        <div className="budget-row-title">
          <h3>{category.label}</h3>
          <p className="meta">
            {formatMoney(category.spent)} spent
            {category.goal > 0 ? (
              <>
                {' '}
                of {formatMoney(category.goal)}
                {pct != null ? ` · ${pct}%` : ''}
                {category.over_budget
                  ? ` · ${formatMoney(Math.abs(category.remaining))} over`
                  : category.remaining > 0
                    ? ` · ${formatMoney(category.remaining)} left`
                    : null}
              </>
            ) : (
              ' · no goal set'
            )}
          </p>
        </div>
        <label className="budget-goal-field">
          <span>Monthly goal</span>
          <div className="budget-goal-input-row">
            <span className="budget-goal-prefix">$</span>
            <input
              className="cell-input budget-goal-input"
              type="number"
              min="0"
              step="1"
              value={draft}
              disabled={saving}
              onChange={(e) => setDraft(e.target.value)}
              onBlur={save}
              onKeyDown={(e) => {
                if (e.key === 'Enter') e.currentTarget.blur()
              }}
              aria-label={`${category.label} monthly budget goal`}
            />
            {category.goal_is_custom ? (
              <button
                type="button"
                className="btn ghost budget-reset"
                disabled={saving}
                onClick={resetDefault}
                title={`Reset to forecast average (${formatMoney(category.goal_default, { compact: true })})`}
              >
                Reset
              </button>
            ) : null}
          </div>
          <span className="budget-goal-hint meta">
            {category.goal_is_custom
              ? `Forecast avg ${formatMoney(category.goal_default, { compact: true })}`
              : 'Defaults to forecast average'}
          </span>
        </label>
      </div>

      <div className="budget-bar-wrap">
        <ResponsiveContainer width="100%" height={56}>
          <BarChart
            layout="vertical"
            data={chartData}
            margin={{ top: 8, right: 16, bottom: 8, left: 0 }}
            barCategoryGap={0}
          >
            <XAxis type="number" domain={[0, domainMax]} hide />
            <YAxis type="category" dataKey="_label" hide width={0} />
            <Tooltip
              content={<VendorTooltip />}
              cursor={{ fill: 'rgba(44, 74, 58, 0.04)' }}
            />
            {vendorKeys.length === 0 ? (
              <Bar
                dataKey="_empty"
                stackId="spend"
                fill="rgba(44, 74, 58, 0.08)"
                isAnimationActive={false}
                radius={[4, 4, 4, 4]}
              />
            ) : (
              vendorKeys.map((name, i) => {
                const isFirst = i === 0
                const isLast = i === vendorKeys.length - 1
                let radius = [0, 0, 0, 0]
                if (isFirst && isLast) radius = [4, 4, 4, 4]
                else if (isFirst) radius = [4, 0, 0, 4]
                else if (isLast) radius = [0, 4, 4, 0]
                return (
                  <Bar
                    key={name}
                    dataKey={name}
                    name={name}
                    stackId="spend"
                    fill={VENDOR_COLORS[i % VENDOR_COLORS.length]}
                    isAnimationActive={false}
                    radius={radius}
                  />
                )
              })
            )}
            {category.goal > 0 ? (
              <ReferenceLine
                x={category.goal}
                stroke={category.over_budget ? 'var(--danger)' : 'var(--moss)'}
                strokeWidth={2}
                strokeDasharray={category.over_budget ? '0' : '4 3'}
                ifOverflow="extendDomain"
              />
            ) : null}
          </BarChart>
        </ResponsiveContainer>
        {category.goal > 0 ? (
          <div
            className={`budget-goal-marker ${category.over_budget ? 'over' : ''}`}
            style={{ left: `${Math.min(96, (category.goal / domainMax) * 100)}%` }}
          >
            <span>Goal {formatMoney(category.goal, { compact: true })}</span>
          </div>
        ) : null}
      </div>

      {vendorKeys.length > 0 ? (
        <ul className="budget-vendor-legend">
          {category.vendors.map((v, i) => (
            <li key={v.name}>
              <span
                className="budget-legend-swatch"
                style={{ background: VENDOR_COLORS[i % VENDOR_COLORS.length] }}
              />
              <span className="budget-legend-name">{v.name}</span>
              <span className="budget-legend-amt">{formatMoney(v.amount)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="meta budget-empty-vendors">No spend in this category yet this month.</p>
      )}

      {category.transactions?.length > 0 ? (
        <div className="budget-txns">
          <button
            type="button"
            className="disclosure panel-toggle"
            aria-expanded={openTxns}
            onClick={() => setOpenTxns((v) => !v)}
          >
            <span className={`chevron ${openTxns ? 'open' : ''}`} aria-hidden>
              ▸
            </span>
            <span className="disclosure-copy">
              <strong>Transactions</strong>
              <span className="meta">
                {category.transaction_count} this month · recategorize one charge or the merchant
              </span>
            </span>
          </button>
          {openTxns ? (
            <ul className="budget-txn-list">
              {category.transactions.map((txn) => {
                const nextKey = drafts[txn.id] ?? category.category_key
                return (
                  <li key={txn.id}>
                    <div>
                      <strong>{txn.merchant_name || txn.name || 'Charge'}</strong>
                      <span className="meta">{txn.date}</span>
                    </div>
                    <strong className="balance">{formatMoney(txn.amount)}</strong>
                    <div className="budget-recat">
                      <select
                        value={nextKey}
                        onChange={(e) =>
                          setDrafts((prev) => ({ ...prev, [txn.id]: e.target.value }))
                        }
                        aria-label={`Category for ${txn.merchant_name || txn.name}`}
                      >
                        {(spendCategories || []).map((opt) => (
                          <option key={opt.key} value={opt.key}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        className="btn small"
                        disabled={saving || nextKey === category.category_key}
                        onClick={() => onRecategorize(txn.id, nextKey, 'transaction')}
                      >
                        This charge
                      </button>
                      <button
                        type="button"
                        className="btn small"
                        disabled={saving || nextKey === category.category_key}
                        onClick={() => onRecategorize(txn.id, nextKey, 'merchant')}
                      >
                        This merchant
                      </button>
                    </div>
                  </li>
                )
              })}
            </ul>
          ) : null}
        </div>
      ) : null}
    </article>
  )
}

export default function BudgetPage() {
  const [yearMonth, setYearMonth] = useState(null)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const load = useCallback(async (ym) => {
    setLoading(true)
    setError(null)
    try {
      const result = await api.budgetMonthly(ym || undefined)
      setData(result)
      setYearMonth(result.year_month)
    } catch (err) {
      setError(err.message || 'Failed to load budget')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(null)
  }, [load])

  const saveGoal = async (categoryKey, amount) => {
    await api.updateBudgetGoal({ category_key: categoryKey, amount })
    await load(yearMonth)
  }

  const recategorize = async (transactionId, categoryKey, applyTo) => {
    try {
      await api.recategorizeBudget({
        transaction_id: transactionId,
        category_key: categoryKey,
        apply_to: applyTo,
      })
      await load(yearMonth)
    } catch (err) {
      setError(err.message || 'Failed to recategorize')
    }
  }

  return (
    <div className="page future-page budget-page">
      <header className="future-hero">
        <p className="meta">Monthly spend</p>
        <h1>Budget tracker</h1>
        <p className="lede">
          Track spending against each forecast category. Bars stack by merchant; the
          marker is your monthly goal. Expand a category to recategorize a charge or
          apply the category to that merchant going forward.
        </p>
      </header>

      <div className="budget-month-nav">
        <button
          type="button"
          className="btn ghost"
          disabled={loading || !data?.prev_year_month}
          onClick={() => load(data.prev_year_month)}
        >
          ← Prev
        </button>
        <strong>{formatMonthLabel(data?.year_month || yearMonth)}</strong>
        <button
          type="button"
          className="btn ghost"
          disabled={loading || !data?.next_year_month}
          onClick={() => load(data.next_year_month)}
        >
          Next →
        </button>
      </div>

      {error ? <p className="status err">{error}</p> : null}

      {loading && !data ? (
        <p className="meta">Loading budget…</p>
      ) : data ? (
        <>
          <div className="budget-summary">
            <div>
              <span className="meta">Spent this month</span>
              <strong>{formatMoney(data.total_spent)}</strong>
            </div>
            <div>
              <span className="meta">Total goals</span>
              <strong>{formatMoney(data.total_goal)}</strong>
            </div>
            <div>
              <span className="meta">Remaining</span>
              <strong
                className={
                  data.total_goal - data.total_spent < 0 ? 'budget-over-text' : ''
                }
              >
                {formatMoney(data.total_goal - data.total_spent)}
              </strong>
            </div>
          </div>

          {data.categories.length === 0 ? (
            <p className="meta">
              No spend categories yet. Sync transactions, then check back.
            </p>
          ) : (
            <div className="budget-list">
              {data.categories.map((cat) => (
                <CategoryBudgetRow
                  key={cat.category_key}
                  category={cat}
                  spendCategories={data.spend_categories}
                  onSaveGoal={saveGoal}
                  onRecategorize={recategorize}
                />
              ))}
            </div>
          )}
        </>
      ) : null}
    </div>
  )
}
