const STORAGE_KEY = 'fc_card_optimizer_v1'

export const EMPTY_STATE = {
  fico_range: '',
  memberships: [],
  current_card_ids: [],
  wallet_saved: false,
  spend: {},
  category_ids: [],
  spend_initialized: false,
  suggestions_applied: false,
  /** When true, rent is left out of "Everything else" (default — often paid by debit). */
  exclude_rent: true,
}

export function loadOptimizerState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { ...EMPTY_STATE }
    const parsed = JSON.parse(raw)
    return {
      fico_range: parsed.fico_range ?? '',
      memberships: Array.isArray(parsed.memberships) ? parsed.memberships : [],
      current_card_ids: Array.isArray(parsed.current_card_ids)
        ? parsed.current_card_ids
        : [],
      wallet_saved: Boolean(parsed.wallet_saved),
      spend:
        parsed.spend && typeof parsed.spend === 'object' ? parsed.spend : {},
      category_ids: Array.isArray(parsed.category_ids) ? parsed.category_ids : [],
      spend_initialized: Boolean(parsed.spend_initialized),
      suggestions_applied: Boolean(parsed.suggestions_applied),
      exclude_rent:
        parsed.exclude_rent === undefined ? true : Boolean(parsed.exclude_rent),
    }
  } catch {
    return { ...EMPTY_STATE }
  }
}

export function saveOptimizerState(state) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
}
