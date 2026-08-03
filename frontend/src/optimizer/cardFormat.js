const MULT_LABELS = {
  all_other: 'everything else',
  dining: 'dining',
  groceries: 'groceries',
  travel: 'travel',
  gas: 'gas',
  streaming: 'streaming',
  drugstores: 'drugstores',
  online_shopping: 'online shopping',
  airfare: 'airfare',
  hotels: 'hotels',
  transit: 'transit',
  entertainment: 'entertainment',
  rotating: 'rotating categories',
  choice_category: 'choice category',
  airline: 'airline purchases',
  rental_cars: 'rental cars',
}

function capitalize(value) {
  return value.charAt(0).toUpperCase() + value.slice(1)
}

export function getMultiplierBreakdown(card) {
  const entries = Object.entries(card.multipliers)
    .filter(([key]) => key !== 'all_other')
    .sort((a, b) => b[1] - a[1])
    .map(([key, mult]) => ({
      label: capitalize(MULT_LABELS[key] ?? key.replace(/_/g, ' ')),
      mult,
    }))

  const base = card.multipliers.all_other
  if (base != null) {
    entries.push({ label: 'Everything else', mult: base })
  }
  return entries
}

export function formatAnnualFee(fee) {
  if (fee == null || fee === 0) return '$0'
  return `$${fee.toLocaleString()}`
}

export function formatAprRange(min, max) {
  if (min == null && max == null) return '—'
  if (min != null && max != null) return `${min}% – ${max}%`
  return `${min ?? max}%`
}

export function formatRewardsSummary(card) {
  const entries = Object.entries(card.multipliers)
    .filter(([key]) => key !== 'all_other')
    .sort((a, b) => b[1] - a[1])
    .map(([key, mult]) => `${mult}x ${MULT_LABELS[key] ?? key}`)

  const base = card.multipliers.all_other
  if (base != null) {
    entries.push(`${base}x on all other purchases`)
  }

  return entries.length ? entries.join('; ') : 'Standard earn on all purchases'
}

export function formatCreditsSummary(card) {
  const parts = []
  if (card.annual_credits.total && card.annual_credits.total > 0) {
    parts.push(`$${card.annual_credits.total.toLocaleString()}/yr in statement credits`)
  }
  if (card.annual_credits.notes) {
    parts.push(card.annual_credits.notes)
  }
  if (card.promotion.value != null && card.promotion.spend != null) {
    const unit = card.promotion.value_unit ?? 'bonus'
    const val =
      card.promotion.value_unit === 'cash'
        ? `$${card.promotion.value}`
        : `${card.promotion.value.toLocaleString()} ${unit}`
    parts.push(
      `Sign-up: ${val} after $${card.promotion.spend.toLocaleString()} in ${card.promotion.time_months} mo`,
    )
  } else if (card.promotion.value_unit === 'cashback_match') {
    parts.push('First-year cashback match')
  }
  return parts.length ? parts.join('; ') : 'No major annual credits'
}

export function groupCardsByProvider(cards) {
  const map = new Map()
  for (const card of cards) {
    const list = map.get(card.provider) ?? []
    list.push(card)
    map.set(card.provider, list)
  }
  return Array.from(map.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([provider, providerCards]) => ({
      provider,
      cards: providerCards.sort((a, b) => a.name.localeCompare(b.name)),
    }))
}
