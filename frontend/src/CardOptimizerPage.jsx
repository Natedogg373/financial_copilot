import { useEffect, useMemo, useState } from 'react'
import {
  formatAnnualFee,
  formatAprRange,
  formatCreditsSummary,
  formatRewardsSummary,
  getMultiplierBreakdown,
  groupCardsByProvider,
} from './optimizer/cardFormat'
import { CARD_CATALOG } from './optimizer/catalog'
import { isCardAvailable, MEMBERSHIP_OPTIONS } from './optimizer/memberships'
import {
  calculateMonthlyPoints,
  computeNetBenefit,
  defaultIncludedCreditIds,
  formatCashValue,
  formatPoints,
  pickBestCardForCategory,
  rankCardsToAdd,
} from './optimizer/pointsCalculator'
import {
  EVERYTHING_ELSE_ID,
  getAvailableCategories,
  getCategoryHint,
  getCategoryLabel,
  sanitizeCategoryIds,
} from './optimizer/spendCategories'
import { EMPTY_STATE, loadOptimizerState, saveOptimizerState } from './optimizer/storage'

const FICO_OPTIONS = ['300-579', '580-669', '670-739', '740-799', '800+']
const KIND_LABEL = {
  general: 'Credit',
  specialized: 'Specialized',
  perk: 'Perk (est.)',
}

function parseAmount(value) {
  const n = parseFloat(value)
  return Number.isFinite(n) && n >= 0 ? n : 0
}

function money(value) {
  return formatCashValue(value, '')
}

function AddCardModal({ catalog, excludedIds, onAdd, onClose }) {
  const available = useMemo(
    () => catalog.filter((c) => !excludedIds.includes(c.id)),
    [catalog, excludedIds],
  )
  const groups = useMemo(() => groupCardsByProvider(available), [available])
  const [selectedId, setSelectedId] = useState(available[0]?.id ?? '')
  const selected = available.find((c) => c.id === selectedId) ?? null

  if (available.length === 0) {
    return (
      <div className="modal-backdrop" onClick={onClose}>
        <div className="modal" onClick={(e) => e.stopPropagation()}>
          <p>All catalog cards are already in your wallet.</p>
          <div className="modal-actions">
            <button type="button" className="btn ghost" onClick={onClose}>
              Close
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal card-picker-modal" onClick={(e) => e.stopPropagation()}>
        <h3>Add credit card</h3>
        <div className="card-picker-body">
          <label htmlFor="card-select">
            Select from catalog
            <select
              id="card-select"
              className="card-catalog-select"
              value={selectedId}
              onChange={(e) =>
                setSelectedId(e.target.value ? Number(e.target.value) : '')
              }
              size={10}
            >
              {groups.map((group) => (
                <optgroup key={group.provider} label={group.provider}>
                  {group.cards.map((card) => (
                    <option key={card.id} value={card.id}>
                      {card.name}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
          <div className="card-picker-preview">
            {selected ? (
              <>
                <p className="meta">{selected.provider}</p>
                <strong>{selected.name}</strong>
                <p className="meta">
                  Fee {formatAnnualFee(selected.annual_fee)} ·{' '}
                  {formatRewardsSummary(selected)}
                </p>
                <p className="meta">{formatCreditsSummary(selected)}</p>
              </>
            ) : (
              <p className="meta">Select a card to preview.</p>
            )}
          </div>
        </div>
        <div className="modal-actions">
          <button type="button" className="btn ghost" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={!selected}
            onClick={() => {
              if (selected) {
                onAdd(selected.id)
                onClose()
              }
            }}
          >
            Add to wallet
          </button>
        </div>
      </div>
    </div>
  )
}

function RecommendationPanel({ searched, candidates, monthlySpend }) {
  const [viewIndex, setViewIndex] = useState(0)
  const [included, setIncluded] = useState({})
  const [detailsOpen, setDetailsOpen] = useState(false)

  const positive = candidates.filter(
    (c) => c.netBenefitDefault.ongoingAnnualValue > 0,
  )
  const signature = positive.map((c) => c.card.id).join(',')

  useEffect(() => {
    setViewIndex(0)
    setIncluded({})
    setDetailsOpen(false)
  }, [signature, searched])

  if (!searched) return null

  if (positive.length === 0) {
    return (
      <div className="optimizer-rec muted">
        <p>
          No catalog card adds positive net value for this spend profile (after
          annual fees). You may already have a strong mix, or try adjusting
          categories.
        </p>
      </div>
    )
  }

  const safeIndex = Math.min(viewIndex, positive.length - 1)
  const cand = positive[safeIndex]
  const card = cand.card
  const includedSet = included[card.id]
    ? new Set(included[card.id])
    : defaultIncludedCreditIds(card)
  const net = computeNetBenefit(
    card,
    cand.incrementalMonthlyValue,
    includedSet,
    monthlySpend,
  )
  const hasUpside = cand.upsideAnnual >= 5 && cand.programMaxRedemption !== null
  const next = positive[safeIndex + 1]
  const multipliers = getMultiplierBreakdown(card)

  let signupNote
  if (!net.signupHasOffer) {
    signupNote =
      card.promotion.value_unit === 'cashback_match'
        ? 'First-year cashback match'
        : 'No sign-up bonus'
  } else if (net.signupQualifies) {
    signupNote = `On track: +${money(net.signupValue)} bonus`
  } else {
    signupNote = `Spend ${money(net.signupSpendShortfall)} more within ${card.promotion.time_months} mo to earn the bonus`
  }

  return (
    <div className="optimizer-rec">
      <p className="panel-label">
        Recommendation
        {positive.length > 1
          ? ` · Option ${safeIndex + 1} of ${positive.length}`
          : ''}
      </p>
      <h3>{card.name}</h3>
      <p className="meta">{card.provider}</p>
      {card.url && (
        <p>
          <a className="btn primary small" href={card.url} target="_blank" rel="noreferrer">
            Official card page
          </a>
        </p>
      )}

      <div className="optimizer-nb-grid">
        <div className="optimizer-nb-stat highlight">
          <span className="meta">Ongoing value / year</span>
          <strong className={net.ongoingAnnualValue >= 0 ? 'ok' : 'err'}>
            {money(net.ongoingAnnualValue)}
          </strong>
          <span className="meta">after {formatAnnualFee(card.annual_fee)} fee</span>
        </div>
        <div className="optimizer-nb-stat">
          <span className="meta">First-year value</span>
          <strong>{money(net.firstYearValue)}</strong>
          <span className="meta">{signupNote}</span>
        </div>
      </div>

      <p className="meta">
        −{money(net.annualFee)} fee + {money(net.pointsValueAnnual)} rewards +{' '}
        {money(net.creditsValue)} credits · valued at {cand.programLabel} baseline
      </p>

      {hasUpside && (
        <p className="meta">
          Upside: ~{money(cand.upsideAnnual)}/yr more if you redeem for{' '}
          {cand.programMaxRedemption}
        </p>
      )}

      {card.credits.length > 0 && (
        <div className="optimizer-credits">
          <p className="panel-label">Credits &amp; perks</p>
          <ul className="optimizer-credit-list">
            {card.credits.map((credit) => {
              const on = includedSet.has(credit.id)
              return (
                <li key={credit.id}>
                  <label>
                    <input
                      type="checkbox"
                      checked={on}
                      onChange={() => {
                        const current =
                          included[card.id] ?? [...defaultIncludedCreditIds(card)]
                        const updated = current.includes(credit.id)
                          ? current.filter((id) => id !== credit.id)
                          : [...current, credit.id]
                        setIncluded((prev) => ({ ...prev, [card.id]: updated }))
                      }}
                    />
                    <span>{credit.label}</span>
                    <em>{KIND_LABEL[credit.kind] || credit.kind}</em>
                    <span>{credit.value > 0 ? money(credit.value) : '—'}</span>
                  </label>
                </li>
              )
            })}
          </ul>
        </div>
      )}

      <div className="row-actions">
        {safeIndex > 0 && (
          <button type="button" className="btn ghost small" onClick={() => setViewIndex(0)}>
            ← Top pick
          </button>
        )}
        {next && (
          <button
            type="button"
            className="btn ghost small"
            onClick={() => setViewIndex(safeIndex + 1)}
          >
            Next option →
          </button>
        )}
        <button
          type="button"
          className="btn ghost small"
          onClick={() => setDetailsOpen((o) => !o)}
        >
          {detailsOpen ? 'Hide details' : 'Rewards & costs'}
        </button>
      </div>

      {detailsOpen && (
        <div className="optimizer-details">
          <ul className="multiplier-list">
            {multipliers.map((m) => (
              <li key={m.label}>
                <span className="mult-badge">{m.mult}x</span> {m.label}
              </li>
            ))}
          </ul>
          <p className="meta">
            APR {formatAprRange(card.apr_min, card.apr_max)} · Fee{' '}
            {formatAnnualFee(card.annual_fee)}
          </p>
        </div>
      )}
    </div>
  )
}

export default function CardOptimizerPage({
  spendProfile,
  walletSuggestions,
  loading,
  error,
  onRefresh,
}) {
  const [state, setState] = useState(() => loadOptimizerState())
  const [showAddCard, setShowAddCard] = useState(false)
  const [walletError, setWalletError] = useState(null)
  const [pickerOpen, setPickerOpen] = useState(false)
  const [pendingId, setPendingId] = useState('')
  const [candidates, setCandidates] = useState([])
  const [recommendationSearched, setRecommendationSearched] = useState(false)

  useEffect(() => {
    saveOptimizerState(state)
  }, [state])

  // Apply high-confidence wallet suggestions once
  useEffect(() => {
    if (!walletSuggestions?.suggestions || state.suggestions_applied) return
    const highIds = walletSuggestions.suggestions
      .filter((s) => s.confidence === 'high' && s.matched_card_id != null)
      .map((s) => s.matched_card_id)
    if (highIds.length === 0) {
      setState((prev) => ({ ...prev, suggestions_applied: true }))
      return
    }
    setState((prev) => {
      const merged = [...new Set([...prev.current_card_ids, ...highIds])]
      return {
        ...prev,
        current_card_ids: merged,
        suggestions_applied: true,
        wallet_saved: false,
      }
    })
  }, [walletSuggestions, state.suggestions_applied])

  // Prefill spend from Plaid once
  useEffect(() => {
    if (!spendProfile || state.spend_initialized) return
    const avg = spendProfile.monthly_avg || {}
    const ids = sanitizeCategoryIds(spendProfile.category_ids || [])
    const spend = {}
    for (const [k, v] of Object.entries(avg)) {
      spend[k] = String(Math.round(Number(v)))
    }
    const rent = Number(spendProfile.rent_monthly_avg) || 0
    if (!state.exclude_rent && rent > 0) {
      spend[EVERYTHING_ELSE_ID] = String(
        Math.round(Number(spend[EVERYTHING_ELSE_ID] || 0) + rent),
      )
    }
    if (spend[EVERYTHING_ELSE_ID] == null) spend[EVERYTHING_ELSE_ID] = '0'
    setState((prev) => ({
      ...prev,
      spend,
      category_ids: ids,
      spend_initialized: true,
    }))
  }, [spendProfile, state.spend_initialized, state.exclude_rent])

  const rentMonthly = Number(spendProfile?.rent_monthly_avg) || 0

  const toggleExcludeRent = () => {
    const nextExclude = !state.exclude_rent
    const rent = rentMonthly
    setRecommendationSearched(false)
    setCandidates([])
    setState((prev) => {
      const currentOther = parseAmount(prev.spend[EVERYTHING_ELSE_ID] ?? '')
      let nextOther = currentOther
      if (rent > 0) {
        nextOther = nextExclude
          ? Math.max(0, currentOther - rent)
          : currentOther + rent
      }
      return {
        ...prev,
        exclude_rent: nextExclude,
        spend: {
          ...prev.spend,
          [EVERYTHING_ELSE_ID]: String(Math.round(nextOther)),
        },
      }
    })
  }

  const catalog = useMemo(
    () => CARD_CATALOG.filter((c) => isCardAvailable(c, state.memberships)),
    [state.memberships],
  )
  const catalogById = useMemo(
    () => new Map(CARD_CATALOG.map((c) => [c.id, c])),
    [],
  )
  const userCards = useMemo(
    () =>
      state.current_card_ids
        .map((id) => catalogById.get(id))
        .filter(Boolean),
    [state.current_card_ids, catalogById],
  )

  const addedIds = state.category_ids
  const allRowIds = useMemo(
    () => [EVERYTHING_ELSE_ID, ...addedIds],
    [addedIds],
  )
  const availableGroups = useMemo(
    () => getAvailableCategories(addedIds),
    [addedIds],
  )
  const firstAvailable = availableGroups[0]?.options[0]?.id ?? ''

  const rowCalculations = useMemo(() => {
    return allRowIds.map((id) => {
      const amount = parseAmount(state.spend[id] ?? '')
      const best = pickBestCardForCategory(userCards, id)
      const points = calculateMonthlyPoints(amount, best?.card, id)
      const value = best ? amount * best.valuePerDollar : 0
      return {
        id,
        amount,
        points,
        mult: best?.multiplier ?? null,
        card: best?.card,
        value,
      }
    })
  }, [allRowIds, state.spend, userCards])

  const totalMonthly = rowCalculations.reduce((s, r) => s + r.amount, 0)
  const totalValue = rowCalculations.reduce((s, r) => s + r.value, 0)

  const update = (patch) => setState((prev) => ({ ...prev, ...patch }))

  const resetFromPlaid = () => {
    setRecommendationSearched(false)
    setCandidates([])
    setState({
      ...EMPTY_STATE,
      fico_range: state.fico_range,
      memberships: state.memberships,
      exclude_rent: state.exclude_rent,
    })
    onRefresh?.()
  }

  const saveWallet = () => {
    if (state.current_card_ids.length === 0) {
      setWalletError('Add at least one credit card to your wallet.')
      return
    }
    setWalletError(null)
    update({ wallet_saved: true })
  }

  const handleFindBestCard = () => {
    setCandidates(rankCardsToAdd(userCards, catalog, allRowIds, state.spend))
    setRecommendationSearched(true)
  }

  const monthsLabel = (spendProfile?.months_used || []).join(', ')

  return (
    <div className="page optimizer-page">
      <header className="hero compact">
        <p className="eyebrow">Card spend optimizer</p>
        <h1>Optimize your card stack</h1>
        <p className="lede">
          Prefill from Plaid spend and matched credit accounts, tweak anything,
          then find the best next card for your wallet.
        </p>
        <div className="row-actions">
          <button
            type="button"
            className="btn ghost small"
            onClick={resetFromPlaid}
            disabled={loading}
          >
            Reset from Plaid
          </button>
        </div>
        {error && <p className="status err">{error}</p>}
        {loading && <p className="status">Loading Plaid spend &amp; card matches…</p>}
      </header>

      <section className="section">
        <div className="section-head">
          <h2>Your wallet</h2>
          <p>
            High-confidence matches from linked credit accounts are pre-selected.
            Confirm or adjust, then save.
          </p>
        </div>

        {walletSuggestions?.suggestions?.length > 0 && (
          <div className="optimizer-suggestions">
            <p className="panel-label">Linked credit accounts</p>
            <ul className="nested-list">
              {walletSuggestions.suggestions.map((s) => (
                <li key={s.account_id} className="optimizer-suggestion-row">
                  <div>
                    <strong>
                      {s.name}
                      {s.mask ? ` ····${s.mask}` : ''}
                    </strong>
                    <span className="meta">
                      {' '}
                      {s.institution_name || 'Institution'}
                      {s.matched_card_name
                        ? ` → ${s.matched_card_name} (${s.confidence})`
                        : ` → no confident match (${s.confidence})`}
                    </span>
                    {!s.matched_card_id && s.candidates?.length > 0 && (
                      <div className="row-actions" style={{ marginTop: '0.35rem' }}>
                        {s.candidates.slice(0, 3).map((c) => (
                          <button
                            key={c.id}
                            type="button"
                            className="btn ghost small"
                            disabled={state.current_card_ids.includes(c.id)}
                            onClick={() =>
                              update({
                                current_card_ids: [
                                  ...new Set([...state.current_card_ids, c.id]),
                                ],
                                wallet_saved: false,
                              })
                            }
                          >
                            {c.name}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                  {s.matched_card_id &&
                    !state.current_card_ids.includes(s.matched_card_id) && (
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() =>
                          update({
                            current_card_ids: [
                              ...state.current_card_ids,
                              s.matched_card_id,
                            ],
                            wallet_saved: false,
                          })
                        }
                      >
                        Add match
                      </button>
                    )}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="optimizer-form-row">
          <label>
            Estimated FICO range
            <select
              value={state.fico_range}
              onChange={(e) =>
                update({ fico_range: e.target.value, wallet_saved: false })
              }
            >
              <option value="">Optional…</option>
              {FICO_OPTIONS.map((range) => (
                <option key={range} value={range}>
                  {range}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="membership-options">
          {MEMBERSHIP_OPTIONS.map((option) => (
            <label key={option.id} className="membership-chip">
              <input
                type="checkbox"
                checked={state.memberships.includes(option.id)}
                onChange={() => {
                  const has = state.memberships.includes(option.id)
                  update({
                    memberships: has
                      ? state.memberships.filter((m) => m !== option.id)
                      : [...state.memberships, option.id],
                    wallet_saved: false,
                  })
                }}
              />
              <span>
                {option.label}
                {option.hint ? <em> — {option.hint}</em> : null}
              </span>
            </label>
          ))}
        </div>

        <div className="wallet-header">
          <p className="panel-label">Cards in wallet</p>
          <button
            type="button"
            className="btn ghost small"
            onClick={() => setShowAddCard(true)}
          >
            + Add credit card
          </button>
        </div>

        {userCards.length === 0 ? (
          <p className="empty">No cards yet. Add from matches above or the catalog.</p>
        ) : (
          <ul className="nested-list wallet-list">
            {userCards.map((card) => (
              <li key={card.id} className="wallet-card">
                <div>
                  <span className="meta">{card.provider}</span>
                  <strong> {card.name}</strong>
                  <p className="meta">
                    Fee {formatAnnualFee(card.annual_fee)} ·{' '}
                    {formatRewardsSummary(card)}
                  </p>
                </div>
                <button
                  type="button"
                  className="btn ghost small danger"
                  onClick={() =>
                    update({
                      current_card_ids: state.current_card_ids.filter(
                        (id) => id !== card.id,
                      ),
                      wallet_saved: false,
                    })
                  }
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}

        {walletError && <p className="status err">{walletError}</p>}
        <div className="row-actions">
          <button type="button" className="btn primary" onClick={saveWallet}>
            Save wallet
          </button>
          {state.wallet_saved && <span className="status ok">Wallet saved</span>}
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Spend &amp; optimize</h2>
          <p>
            {monthsLabel
              ? `From your last complete months (${monthsLabel}) — edit freely.`
              : 'Enter monthly spend by category, then find the best card to add.'}
          </p>
        </div>

        {!state.wallet_saved && (
          <p className="meta">Save your wallet above to unlock optimization.</p>
        )}

        {state.wallet_saved && (
          <>
            {rentMonthly > 0 && (
              <label className="membership-chip exclude-rent-toggle">
                <input
                  type="checkbox"
                  checked={state.exclude_rent}
                  onChange={toggleExcludeRent}
                />
                <span>
                  Exclude rent from spend
                  <em>
                    {' '}
                    — ~{formatCashValue(rentMonthly, '/mo')} detected; often paid
                    by debit to avoid card fees
                  </em>
                </span>
              </label>
            )}

            <div className="table-wrap">
              <table className="data-table spend-table">
                <thead>
                  <tr>
                    <th>Category</th>
                    <th className="align-right">Est. monthly</th>
                    <th>Best card</th>
                    <th className="align-right">Value</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {rowCalculations.map((row) => (
                    <tr
                      key={row.id}
                      className={
                        row.id === EVERYTHING_ELSE_ID ? 'everything-else-row' : ''
                      }
                    >
                      <td>
                        {getCategoryLabel(row.id)}
                        {getCategoryHint(row.id) ? (
                          <span className="meta"> · {getCategoryHint(row.id)}</span>
                        ) : null}
                      </td>
                      <td className="align-right">
                        <input
                          className="spend-input"
                          inputMode="decimal"
                          value={state.spend[row.id] ?? ''}
                          onChange={(e) => {
                            const v = e.target.value
                            if (v === '' || /^\d*\.?\d*$/.test(v)) {
                              update({
                                spend: { ...state.spend, [row.id]: v },
                              })
                              setRecommendationSearched(false)
                              setCandidates([])
                            }
                          }}
                        />
                      </td>
                      <td>
                        {row.card
                          ? `${row.card.name}${row.mult != null ? ` (${row.mult}x)` : ''}`
                          : '—'}
                      </td>
                      <td className="align-right">
                        {row.amount > 0 ? formatCashValue(row.value) : '—'}
                      </td>
                      <td>
                        {row.id !== EVERYTHING_ELSE_ID && (
                          <button
                            type="button"
                            className="btn ghost small"
                            onClick={() => {
                              const nextSpend = { ...state.spend }
                              delete nextSpend[row.id]
                              update({
                                category_ids: addedIds.filter((id) => id !== row.id),
                                spend: nextSpend,
                              })
                              setRecommendationSearched(false)
                            }}
                          >
                            Remove
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="add-category-bar">
              {!pickerOpen ? (
                <button
                  type="button"
                  className="btn ghost small"
                  disabled={availableGroups.length === 0}
                  onClick={() => {
                    setPickerOpen(true)
                    setPendingId(firstAvailable)
                  }}
                >
                  + Add category
                </button>
              ) : (
                <div className="category-picker">
                  <select
                    value={pendingId || firstAvailable}
                    onChange={(e) => setPendingId(e.target.value)}
                  >
                    {availableGroups.map((group) => (
                      <optgroup
                        key={group.name}
                        label={
                          group.description
                            ? `${group.name} — ${group.description}`
                            : group.name
                        }
                      >
                        {group.options.map((opt) => (
                          <option key={opt.id} value={opt.id}>
                            {opt.isSubOption ? `↳ ${opt.label}` : opt.label}
                          </option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="btn primary small"
                    onClick={() => {
                      if (!pendingId || addedIds.includes(pendingId)) return
                      update({
                        category_ids: [...addedIds, pendingId],
                        spend: {
                          ...state.spend,
                          [pendingId]: state.spend[pendingId] ?? '',
                        },
                      })
                      setPendingId('')
                      setPickerOpen(false)
                    }}
                  >
                    Add
                  </button>
                  <button
                    type="button"
                    className="btn ghost small"
                    onClick={() => setPickerOpen(false)}
                  >
                    Cancel
                  </button>
                </div>
              )}
            </div>

            <p className="meta">
              Total {formatCashValue(totalMonthly, '/mo')} · wallet value{' '}
              {formatCashValue(totalValue, '/mo')}
              {userCards.length > 0
                ? ` · ${formatPoints(
                    rowCalculations.reduce((s, r) => s + r.points, 0),
                  )}`
                : ''}
            </p>

            <div className="row-actions">
              <button
                type="button"
                className="btn primary"
                disabled={
                  userCards.length === 0 ||
                  totalMonthly <= 0 ||
                  catalog.length <= userCards.length
                }
                onClick={handleFindBestCard}
              >
                Find best card to add
              </button>
            </div>

            <RecommendationPanel
              searched={recommendationSearched}
              candidates={candidates}
              monthlySpend={totalMonthly}
            />
          </>
        )}
      </section>

      {showAddCard && (
        <AddCardModal
          catalog={catalog}
          excludedIds={state.current_card_ids}
          onAdd={(id) =>
            update({
              current_card_ids: [...state.current_card_ids, id],
              wallet_saved: false,
            })
          }
          onClose={() => setShowAddCard(false)}
        />
      )}
    </div>
  )
}
