/**
 * Bundled credit-card catalog. Ids are 1-based index into cardCatalog.json
 * (must stay in sync with backend/app/data/card_catalog.json).
 */

import rawCatalog from './cardCatalog.json'

function toCard(entry, index) {
  const credits = entry.credits ?? []
  const multipliers = {}
  for (const [key, value] of Object.entries(entry)) {
    if (key.startsWith('mult_') && typeof value === 'number') {
      multipliers[key.slice('mult_'.length)] = value
    }
  }
  const creditsTotal = credits.reduce((sum, c) => sum + (c.value || 0), 0)

  return {
    id: index + 1,
    name: entry.name,
    provider: entry.provider,
    annual_fee: entry.annual_fee ?? null,
    apr_min: entry.apr_min ?? null,
    apr_max: entry.apr_max ?? null,
    fico_min: entry.fico_min ?? null,
    fico_max: entry.fico_max ?? null,
    is_travel_card: entry.is_travel_card ?? false,
    membership: entry.membership ?? null,
    points_program: entry.points_program ?? null,
    url: entry.url ?? null,
    notes: entry.notes ?? null,
    promotion: {
      value: entry.promotion_value ?? null,
      value_unit: entry.promotion_value_unit ?? null,
      spend: entry.promotion_spend ?? null,
      time_months: entry.promotion_time_months ?? null,
    },
    annual_credits: {
      total: credits.length ? creditsTotal : 0,
      notes: credits.length ? credits.map((c) => c.label).join('; ') : null,
    },
    credits,
    multipliers,
  }
}

export const CARD_CATALOG = (rawCatalog.cards || []).map(toCard)
