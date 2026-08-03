export const CASH_PROGRAM = {
  id: 'cash',
  label: 'Cash back',
  baselineCents: 1.0,
  maxCents: 1.0,
}

export const REWARDS_PROGRAMS = {
  cash: CASH_PROGRAM,
  chase_ur: {
    id: 'chase_ur',
    label: 'Chase Ultimate Rewards',
    baselineCents: 1.0,
    maxCents: 2.0,
    maxRedemption: 'transfers to airline & hotel partners',
  },
  amex_mr: {
    id: 'amex_mr',
    label: 'Amex Membership Rewards',
    baselineCents: 1.0,
    maxCents: 2.0,
    maxRedemption: 'transfers to airline & hotel partners',
  },
  capone_miles: {
    id: 'capone_miles',
    label: 'Capital One Miles',
    baselineCents: 1.0,
    maxCents: 1.7,
    maxRedemption: 'transfers to travel partners',
  },
  citi_typ: {
    id: 'citi_typ',
    label: 'Citi ThankYou Points',
    baselineCents: 1.0,
    maxCents: 1.7,
    maxRedemption: 'transfers to travel partners',
  },
  bilt: {
    id: 'bilt',
    label: 'Bilt Rewards',
    baselineCents: 1.0,
    maxCents: 2.0,
    maxRedemption: 'transfers to travel partners',
  },
  usbank_ar: {
    id: 'usbank_ar',
    label: 'U.S. Bank Altitude Reserve',
    baselineCents: 1.0,
    maxCents: 1.5,
    maxRedemption: 'travel redemptions (1.5¢/point)',
  },
  hilton: {
    id: 'hilton',
    label: 'Hilton Honors',
    baselineCents: 0.4,
    maxCents: 0.7,
    maxRedemption: 'Hilton hotel stays',
  },
  marriott: {
    id: 'marriott',
    label: 'Marriott Bonvoy',
    baselineCents: 0.7,
    maxCents: 0.9,
    maxRedemption: 'Marriott hotel stays',
  },
  united: {
    id: 'united',
    label: 'United MileagePlus',
    baselineCents: 1.1,
    maxCents: 1.4,
    maxRedemption: 'United flights',
  },
  delta: {
    id: 'delta',
    label: 'Delta SkyMiles',
    baselineCents: 1.1,
    maxCents: 1.4,
    maxRedemption: 'Delta flights',
  },
  aa: {
    id: 'aa',
    label: 'American AAdvantage',
    baselineCents: 1.2,
    maxCents: 1.5,
    maxRedemption: 'American Airlines flights',
  },
  southwest: {
    id: 'southwest',
    label: 'Southwest Rapid Rewards',
    baselineCents: 1.3,
    maxCents: 1.4,
    maxRedemption: 'Southwest flights',
  },
}

export function getProgram(programId) {
  if (!programId) return CASH_PROGRAM
  return REWARDS_PROGRAMS[programId] ?? CASH_PROGRAM
}
