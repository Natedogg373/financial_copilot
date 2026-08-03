export const EVERYTHING_ELSE_ID = 'all_other'

export const SPEND_CATEGORY_GROUPS = [
  {
    name: 'Everyday',
    options: [
      { id: 'dining', label: 'Dining' },
      { id: 'groceries', label: 'Groceries' },
      { id: 'gas', label: 'Gas' },
      { id: 'drugstores', label: 'Drugstores' },
      { id: 'transit', label: 'Transit' },
      { id: 'entertainment', label: 'Entertainment' },
      { id: 'streaming', label: 'Streaming' },
    ],
  },
  {
    name: 'Travel',
    description: 'Use total OR split into components — not both',
    options: [
      {
        id: 'travel',
        label: 'Travel (total)',
        hint: 'Annual travel ÷ 12 if not monthly',
        blocks: ['airfare', 'hotels', 'rental_cars'],
      },
      {
        id: 'airfare',
        label: 'Flights',
        isSubOption: true,
        blockedBy: ['travel'],
        hint: 'Annual ÷ 12 if occasional',
      },
      {
        id: 'hotels',
        label: 'Hotels',
        isSubOption: true,
        blockedBy: ['travel'],
        hint: 'Annual ÷ 12 if occasional',
      },
      {
        id: 'rental_cars',
        label: 'Rental cars',
        isSubOption: true,
        blockedBy: ['travel'],
        hint: 'Annual ÷ 12 if occasional',
      },
    ],
  },
  {
    name: 'Online shopping',
    description: 'All-in-one OR split out Amazon',
    options: [
      {
        id: 'online_shopping',
        label: 'Online shopping (all)',
        hint: 'Single bucket for all online purchases',
        blocks: ['online_shopping_other', 'amazon_prime'],
      },
      {
        id: 'online_shopping_other',
        label: 'Online shopping (excl. Amazon)',
        isSubOption: true,
        blockedBy: ['online_shopping'],
      },
      {
        id: 'amazon_prime',
        label: 'Amazon & Prime',
        isSubOption: true,
        blockedBy: ['online_shopping'],
      },
    ],
  },
  {
    name: 'Other',
    options: [
      {
        id: 'airline',
        label: 'Airline purchases (co-brand)',
        hint: 'Spend on a specific airline card',
      },
    ],
  },
]

const ALL_OPTIONS = SPEND_CATEGORY_GROUPS.flatMap((g) => g.options)

export const CATEGORY_BY_ID = new Map(ALL_OPTIONS.map((o) => [o.id, o]))

export function getCategoryLabel(id) {
  if (id === EVERYTHING_ELSE_ID) return 'Everything else'
  return CATEGORY_BY_ID.get(id)?.label ?? id
}

export function getCategoryHint(id) {
  return CATEGORY_BY_ID.get(id)?.hint
}

export function canAddCategory(id, activeIds) {
  const option = CATEGORY_BY_ID.get(id)
  if (!option || activeIds.includes(id)) return false
  if (option.blockedBy?.some((b) => activeIds.includes(b))) return false
  for (const active of activeIds) {
    const activeOpt = CATEGORY_BY_ID.get(active)
    if (activeOpt?.blocks?.includes(id)) return false
  }
  return true
}

export function getAvailableCategories(activeIds) {
  return SPEND_CATEGORY_GROUPS.map((group) => ({
    ...group,
    options: group.options.filter((o) => canAddCategory(o.id, activeIds)),
  })).filter((g) => g.options.length > 0)
}

/** Apply mutex rules when hydrating from Plaid (prefer splits over coarse buckets). */
export function sanitizeCategoryIds(ids) {
  const set = new Set(ids)
  if (set.has('travel') && (set.has('airfare') || set.has('hotels') || set.has('rental_cars'))) {
    set.delete('travel')
  }
  if (
    set.has('online_shopping') &&
    (set.has('online_shopping_other') || set.has('amazon_prime'))
  ) {
    set.delete('online_shopping')
  }
  return [...set]
}
