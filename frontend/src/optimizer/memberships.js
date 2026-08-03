export const MEMBERSHIP_OPTIONS = [
  {
    id: 'usaa',
    label: 'USAA eligible',
    hint: 'Active/former military or eligible family',
  },
  {
    id: 'navy_federal',
    label: 'Navy Federal member',
    hint: 'Military, veterans, DoD & family',
  },
  {
    id: 'costco',
    label: 'Costco member',
    hint: 'Required for the Costco Anywhere Visa',
  },
  {
    id: 'amazon_prime',
    label: 'Amazon Prime member',
    hint: 'Unlocks the Prime Visa earn rate',
  },
]

export function isCardAvailable(card, optedInMemberships) {
  if (!card.membership) return true
  return optedInMemberships.includes(card.membership)
}
