import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'
import TaxesPage from './TaxesPage'

vi.mock('./api', () => ({
  api: {
    taxOverview: vi.fn(),
    taxYear: vi.fn(),
    updateTaxDocument: vi.fn(),
    uploadTaxDocumentFile: vi.fn(),
    taxDocumentFileUrl: (id) => `/api/tax/documents/${id}/file`,
  },
  formatClientError: (err) => String(err?.message || err),
}))

const w2 = {
  id: 1,
  form_type: 'W-2',
  kind: 'form',
  issuer: 'Example Corp',
  status: 'received',
  received_date: '2027-01-12',
  has_file: false,
}
const offer = {
  id: 2,
  form_type: 'Offer letter',
  kind: 'supporting',
  issuer: 'Example Corp',
  status: 'received',
  received_date: '2026-06-01',
  has_file: false,
}

const overview = {
  prep_year: 2026,
  years: [
    {
      year: 2026,
      status: 'preparing',
      is_prep_year: true,
      filing_method: 'FreeTaxUSA',
      readiness: { in_hand: 1, expected: 1, missing: 0, total: 1 },
      document_count: 1,
      missing_docs: false,
      refund_or_owed: null,
      refund_or_owed_confirmed: true,
    },
    {
      year: 2025,
      status: 'unknown',
      is_prep_year: false,
      filing_method: null,
      readiness: { in_hand: 0, expected: 0, missing: 0, total: 0 },
      document_count: 1,
      missing_docs: false,
      refund_or_owed: 1200,
      refund_or_owed_confirmed: false,
    },
  ],
}

const year2026 = {
  is_prep_year: true,
  year: {
    year: 2026,
    status: 'preparing',
    filing_method: 'FreeTaxUSA',
    states: ['CA'],
    refund_or_owed: null,
    refund_or_owed_confirmed: true,
  },
  deadline: '2027-04-15',
  days_until_deadline: 104,
  readiness: { in_hand: 1, expected: 1, missing: 0, total: 1 },
  documents: [w2, offer],
  documents_by_status: {
    expected: [],
    available_in_portal: [],
    received: [w2, offer],
  },
  matters: [{ id: 10, title: 'Open 401k flag', severity: 'watch', status: 'open' }],
  resolved: [{ id: 11, title: 'State residency settled', severity: 'info', status: 'resolved' }],
  questions: [],
  exercises: [],
}

const year2025 = {
  is_prep_year: false,
  year: {
    year: 2025,
    status: 'unknown',
    filing_method: null,
    accepted_date: null,
    filed_date: null,
    refund_or_owed: 1200,
    refund_or_owed_confirmed: false,
  },
  documents: [
    {
      id: 3,
      form_type: 'IRS acceptance',
      kind: 'filing_confirmation',
      issuer: 'IRS',
      status: 'received',
      has_file: false,
    },
  ],
  matters: [],
  resolved: [],
  questions: [],
  exercises: [],
  readiness: { in_hand: 0, expected: 0, missing: 0, total: 0 },
}

afterEach(() => {
  cleanup()
})

beforeEach(() => {
  api.taxOverview.mockResolvedValue(overview)
  api.taxYear.mockImplementation(async (year) => (year === 2026 ? year2026 : year2025))
})

describe('TaxesPage polish', () => {
  it('keeps resolved items and supporting docs out of the prep checklist', async () => {
    render(<TaxesPage />)

    expect(await screen.findByRole('heading', { name: 'Tax year 2026' })).toBeInTheDocument()
    expect(screen.getByText('1 of 1 forms in')).toBeInTheDocument()
    expect(screen.getByText('W-2')).toBeInTheDocument()
    expect(screen.getByText('Open 401k flag')).toBeInTheDocument()
    expect(screen.queryByText('Offer letter')).not.toBeInTheDocument()
    expect(screen.queryByText('State residency settled')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /supporting/i }))
    expect(screen.getByText('Offer letter')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /resolved/i }))
    expect(screen.getByText('State residency settled')).toBeInTheDocument()
  })

  it('archives unknown older years and labels an unconfirmed refund as likely', async () => {
    render(<TaxesPage />)
    await screen.findByRole('heading', { name: 'Tax year 2026' })

    fireEvent.click(screen.getByRole('button', { name: '2025' }))
    expect(await screen.findByRole('heading', { name: 'Tax year 2025' })).toBeInTheDocument()
    expect(screen.getByText('Unknown')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'What matters this year' })).not.toBeInTheDocument()
    expect(screen.getByText(/likely Refund/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /archive/i }))
    const archiveList = document.querySelector('.tax-archive')
    expect(within(archiveList).getByText(/likely/i)).toBeInTheDocument()
  })
})
