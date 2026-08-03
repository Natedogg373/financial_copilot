import { EVERYTHING_ELSE_ID } from './spendCategories'
import { getProgram } from './rewardsPrograms'

const CATEGORY_TO_MULTIPLIER = {
  [EVERYTHING_ELSE_ID]: 'all_other',
  dining: 'dining',
  groceries: 'groceries',
  gas: 'gas',
  travel: 'travel',
  airfare: 'airfare',
  hotels: 'hotels',
  rental_cars: 'rental_cars',
  streaming: 'streaming',
  drugstores: 'drugstores',
  online_shopping: 'online_shopping',
  online_shopping_other: 'online_shopping',
  amazon_prime: 'online_shopping',
  transit: 'transit',
  entertainment: 'entertainment',
  airline: 'airline',
}

export function getMultiplierForCategory(card, categoryId) {
  const key = CATEGORY_TO_MULTIPLIER[categoryId] ?? 'all_other'
  if (card.multipliers[key] != null) return card.multipliers[key]
  if (card.multipliers.all_other != null) return card.multipliers.all_other
  return 1
}

export function calculateMonthlyPoints(monthlySpend, card, categoryId) {
  if (!card || monthlySpend <= 0) return 0
  const mult = getMultiplierForCategory(card, categoryId)
  return Math.round(monthlySpend * mult)
}

export function pointValueDollars(card) {
  return getProgram(card.points_program).baselineCents / 100
}

export function categoryValuePerDollar(card, categoryId) {
  return getMultiplierForCategory(card, categoryId) * pointValueDollars(card)
}

export function pickBestCardForCategory(cards, categoryId) {
  if (cards.length === 0) return null
  let best = null
  for (const card of cards) {
    const valuePerDollar = categoryValuePerDollar(card, categoryId)
    if (!best || valuePerDollar > best.valuePerDollar) {
      best = {
        card,
        multiplier: getMultiplierForCategory(card, categoryId),
        valuePerDollar,
      }
    }
  }
  return best
}

export function formatPoints(points) {
  return `${points.toLocaleString()} pts`
}

export function formatCashValue(amount, suffix = '/mo') {
  const formatted = new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(amount)
  return suffix ? `${formatted}${suffix}` : formatted
}

function parseSpend(value) {
  const n = parseFloat(value)
  return Number.isFinite(n) && n >= 0 ? n : 0
}

export function computeWalletMonthlyValue(wallet, categoryIds, spendByCategory) {
  if (wallet.length === 0) return 0
  return categoryIds.reduce((total, catId) => {
    const amount = parseSpend(spendByCategory[catId] ?? '')
    const best = pickBestCardForCategory(wallet, catId)
    return total + (best ? amount * best.valuePerDollar : 0)
  }, 0)
}

export function signupBonusCash(card) {
  const p = card.promotion
  if (p.value == null) return 0
  if (p.value_unit === 'cash') return p.value
  if (p.value_unit === 'points' || p.value_unit === 'miles') {
    return p.value * pointValueDollars(card)
  }
  return 0
}

export function creditIncludedByDefault(credit) {
  return credit.kind !== 'perk'
}

export function defaultIncludedCreditIds(card) {
  return new Set((card.credits ?? []).filter(creditIncludedByDefault).map((c) => c.id))
}

export function computeNetBenefit(
  card,
  incrementalMonthlyValue,
  includedCreditIds,
  optimalMonthlySpend,
) {
  const annualFee = card.annual_fee ?? 0
  const pointsValueAnnual = incrementalMonthlyValue * 12
  const creditsValue = (card.credits ?? [])
    .filter((c) => includedCreditIds.has(c.id))
    .reduce((sum, c) => sum + (c.value || 0), 0)
  const ongoingAnnualValue = -annualFee + pointsValueAnnual + creditsValue

  const p = card.promotion
  const signupHasOffer = p.value != null && p.spend != null && p.time_months != null
  const signupValue = signupBonusCash(card)

  let signupQualifies = false
  let signupSpendShortfall = 0
  if (signupHasOffer) {
    const projected = optimalMonthlySpend * p.time_months
    signupQualifies = projected >= p.spend
    signupSpendShortfall = Math.max(0, p.spend - projected)
  }

  const firstYearValue = ongoingAnnualValue + (signupQualifies ? signupValue : 0)

  return {
    annualFee,
    pointsValueAnnual,
    creditsValue,
    ongoingAnnualValue,
    signupHasOffer,
    signupValue,
    signupQualifies,
    signupSpendShortfall,
    firstYearValue,
  }
}

export function rankCardsToAdd(currentWallet, catalog, categoryIds, spendByCategory) {
  const ownedIds = new Set(currentWallet.map((c) => c.id))
  const candidates = catalog.filter((c) => !ownedIds.has(c.id))
  if (candidates.length === 0 || currentWallet.length === 0) return []

  const currentValue = computeWalletMonthlyValue(
    currentWallet,
    categoryIds,
    spendByCategory,
  )
  const optimalMonthlySpend = categoryIds.reduce(
    (sum, id) => sum + parseSpend(spendByCategory[id] ?? ''),
    0,
  )

  const ranked = candidates.map((card) => {
    const program = getProgram(card.points_program)
    const upsidePerPoint = (program.maxCents - program.baselineCents) / 100

    const newValue = computeWalletMonthlyValue(
      [...currentWallet, card],
      categoryIds,
      spendByCategory,
    )
    const incrementalMonthlyValue = Math.max(0, newValue - currentValue)

    let candidateMonthlyPoints = 0
    for (const catId of categoryIds) {
      const amount = parseSpend(spendByCategory[catId] ?? '')
      if (amount <= 0) continue
      const candValue = categoryValuePerDollar(card, catId)
      const currentBest =
        pickBestCardForCategory(currentWallet, catId)?.valuePerDollar ?? 0
      if (candValue > currentBest) {
        candidateMonthlyPoints += amount * getMultiplierForCategory(card, catId)
      }
    }
    const upsideAnnual = candidateMonthlyPoints * 12 * upsidePerPoint

    const netBenefitDefault = computeNetBenefit(
      card,
      incrementalMonthlyValue,
      defaultIncludedCreditIds(card),
      optimalMonthlySpend,
    )
    return {
      card,
      incrementalMonthlyValue,
      candidateMonthlyPoints,
      programLabel: program.label,
      programMaxRedemption: program.maxRedemption ?? null,
      upsideAnnual,
      netBenefitDefault,
    }
  })

  ranked.sort(
    (a, b) =>
      b.netBenefitDefault.ongoingAnnualValue - a.netBenefitDefault.ongoingAnnualValue,
  )
  return ranked
}
