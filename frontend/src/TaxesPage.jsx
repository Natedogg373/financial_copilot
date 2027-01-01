import { useCallback, useEffect, useRef, useState } from 'react'
import { api, formatClientError } from './api'

function formatMoney(value) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(Number(value))
}

function formatMoneyExact(value) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 2,
  }).format(Number(value))
}

function formatDay(iso) {
  if (!iso) return '—'
  const d = new Date(`${iso}T00:00:00`)
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

function formatDeadline(iso) {
  if (!iso) return '—'
  const d = new Date(`${iso}T00:00:00`)
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

function countdownLabel(days) {
  if (days == null || Number.isNaN(Number(days))) return ''
  const n = Number(days)
  if (n > 1) return `${n} days left`
  if (n === 1) return 'Due tomorrow'
  if (n === 0) return 'Due today'
  if (n === -1) return '1 day past due'
  return `${Math.abs(n)} days past due`
}

function statusLabel(status) {
  return (
    {
      preparing: 'Preparing',
      filed: 'Filed',
      accepted: 'Accepted',
      amended: 'Amended',
      unknown: 'Unknown',
      not_tracked: 'Unknown',
      expected: 'Waiting',
      available_in_portal: 'In portal',
      received: 'In hand',
      not_needed: 'Not needed',
    }[status] || status
  )
}

function refundCopy(amount, confirmed) {
  if (amount == null || Number.isNaN(Number(amount))) return '—'
  const likely = confirmed === false ? 'likely ' : ''
  if (Number(amount) >= 0) return `${likely}Refund ${formatMoney(amount)}`
  return `${likely}Owed ${formatMoney(Math.abs(amount))}`
}

function docKind(doc) {
  return (doc?.kind || 'form').toLowerCase()
}

function docsOfKind(docs, kind) {
  return (docs || []).filter((d) => docKind(d) === kind)
}

function RichText({ text }) {
  if (!text) return null
  const blocks = String(text).split(/\n{2,}/)
  return (
    <div className="tax-md">
      {blocks.map((block, i) => (
        <p key={i}>
          {block.split('\n').map((line, li) => (
            <span key={li}>
              {li > 0 ? <br /> : null}
              {line.split(/(\*\*[^*]+\*\*)/g).map((chunk, ci) =>
                chunk.startsWith('**') && chunk.endsWith('**') ? (
                  <strong key={ci}>{chunk.slice(2, -2)}</strong>
                ) : (
                  chunk
                ),
              )}
            </span>
          ))}
        </p>
      ))}
    </div>
  )
}

function FormRow({ doc, onMarkReceived, onAttach, attaching }) {
  const inputRef = useRef(null)
  return (
    <li className={`tax-form-row tax-form-${doc.status}`}>
      <div className="tax-form-copy">
        <strong>{doc.form_type}</strong>
        <span className="meta">
          {docKind(doc) === 'supporting'
            ? 'Supporting'
            : docKind(doc) === 'filing_confirmation'
              ? 'Filing confirmation'
              : null}
          {docKind(doc) !== 'form' ? ' · ' : ''}
          {doc.issuer || 'Issuer TBD'}
          {doc.account_hint ? ` · ${doc.account_hint}` : ''}
        </span>
      </div>
      <span className="tax-form-date tabular">
        {doc.status === 'received'
          ? doc.received_date
            ? formatDay(doc.received_date)
            : 'On file'
          : doc.expected_by
            ? formatDay(doc.expected_by)
            : '—'}
      </span>
      <div className="tax-form-actions">
        {doc.has_file ? (
          <a
            className="tax-icon-btn"
            href={api.taxDocumentFileUrl(doc.id)}
            download={doc.filename || `${doc.form_type}.pdf`}
            title="Download"
          >
            ↓
          </a>
        ) : null}
        {doc.status !== 'received' && doc.status !== 'not_needed' ? (
          <button type="button" className="btn small" onClick={() => onMarkReceived(doc)}>
            Mark in
          </button>
        ) : null}
        <button
          type="button"
          className="btn small"
          disabled={attaching === doc.id}
          onClick={() => inputRef.current?.click()}
        >
          {doc.has_file ? 'Replace' : 'Attach'}
        </button>
        <input
          ref={inputRef}
          type="file"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (file) onAttach(doc, file)
          }}
        />
      </div>
    </li>
  )
}

function CollapsedGroup({ title, count, children, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen)
  if (!count) return null
  return (
    <div className="tax-collapsed">
      <button
        type="button"
        className="disclosure-head tax-collapsed-head"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <h3>
          {title} <span className="meta">{count}</span>
        </h3>
        <span className="disclosure-chevron">{open ? '▾' : '▸'}</span>
      </button>
      {open ? children : null}
    </div>
  )
}

function MatterCard({ item, children, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <article className={`tax-matter tax-sev-${item.severity || 'info'}`}>
      <button type="button" className="tax-matter-head" onClick={() => setOpen((v) => !v)}>
        <span className="tax-sev-dot" aria-hidden />
        <span className="tax-matter-copy">
          <strong>{item.title}</strong>
          {item.amount != null ? <span className="tabular">{formatMoney(item.amount)}</span> : null}
        </span>
        <span className="disclosure-chevron">{open ? '▾' : '▸'}</span>
      </button>
      {open ? (
        <div className="tax-matter-body">
          {item.detail ? <RichText text={item.detail} /> : null}
          {children}
        </div>
      ) : null}
    </article>
  )
}

export default function TaxesPage() {
  const [overview, setOverview] = useState(null)
  const [year, setYear] = useState(null)
  const [detail, setDetail] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [archiveOpen, setArchiveOpen] = useState(false)
  const [attaching, setAttaching] = useState(null)

  const loadOverview = useCallback(async () => {
    const data = await api.taxOverview()
    setOverview(data)
    return data
  }, [])

  const loadYear = useCallback(async (y) => {
    const data = await api.taxYear(y)
    setDetail(data)
    return data
  }, [])

  const refresh = useCallback(
    async (selected) => {
      setLoading(true)
      setError(null)
      try {
        const ov = await loadOverview()
        const nextYear = selected ?? year ?? ov.prep_year
        setYear(nextYear)
        try {
          await loadYear(nextYear)
        } catch (err) {
          if (err.status === 404) setDetail(null)
          else throw err
        }
      } catch (err) {
        setError(formatClientError(err))
      } finally {
        setLoading(false)
      }
    },
    [loadOverview, loadYear, year],
  )

  useEffect(() => {
    refresh()
    // First load only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const selectYear = async (y) => {
    setYear(y)
    setLoading(true)
    setError(null)
    try {
      await loadYear(y)
    } catch (err) {
      if (err.status === 404) setDetail(null)
      else setError(formatClientError(err))
    } finally {
      setLoading(false)
    }
  }

  const markReceived = async (doc) => {
    try {
      await api.updateTaxDocument(doc.id, { status: 'received' })
      await refresh(year)
    } catch (err) {
      setError(formatClientError(err))
    }
  }

  const attachFile = async (doc, file) => {
    setAttaching(doc.id)
    try {
      await api.uploadTaxDocumentFile(doc.id, file)
      await refresh(year)
    } catch (err) {
      setError(formatClientError(err))
    } finally {
      setAttaching(null)
    }
  }

  const years = overview?.years || []
  const yearButtons = years.length
    ? years.map((row) => row.year)
    : overview?.prep_year
      ? [overview.prep_year]
      : []
  const isPrep = Boolean(detail?.is_prep_year)
  const ready = detail?.readiness
  const expected = ready?.expected || 0
  const inHand = ready?.in_hand || 0
  const pct = expected ? Math.round((inHand / expected) * 100) : 0

  const groups = [
    { key: 'expected', title: 'Waiting on' },
    { key: 'available_in_portal', title: 'Ready in portal' },
    { key: 'received', title: 'In hand' },
  ]

  return (
    <div className="page future-page tax-page">
      <header className="future-hero tax-hero">
        <p className="home-kicker">Filing season</p>
        <h1>Taxes</h1>
        <p className="lede">
          Prep the current return, then keep prior years as a quiet archive.
        </p>
      </header>

      {error ? <p className="status err">{error}</p> : null}

      <div className="tax-year-switch" role="tablist" aria-label="Tax year">
        {yearButtons.map((y) => (
          <button
            key={y}
            type="button"
            className={`seg-btn ${year === y ? 'active' : ''}`}
            onClick={() => selectYear(y)}
          >
            {y}
          </button>
        ))}
      </div>

      {loading && !detail ? <p className="empty">Loading tax year…</p> : null}

      {!loading && !years.length && !detail ? (
        <p className="empty tax-empty">
          Nothing on file yet. Years and forms are added by the copilot — this page
          stays read-first.
        </p>
      ) : null}

      {detail && isPrep ? (
        <>
          <section className="tax-header-card">
            <div>
              <p className="tax-eyebrow">{statusLabel(detail.year.status)}</p>
              <h2>Tax year {detail.year.year}</h2>
              <p className="meta">
                Due {formatDeadline(detail.deadline)}
                {detail.days_until_deadline != null
                  ? ` · ${countdownLabel(detail.days_until_deadline)}`
                  : ''}
                {detail.year.filing_method ? ` · ${detail.year.filing_method}` : ''}
                {(detail.year.states || []).length
                  ? ` · ${(detail.year.states || []).join(', ')}`
                  : ''}
              </p>
            </div>
            <div className="tax-meter" aria-label={`${inHand} of ${expected} forms in`}>
              <div className="tax-meter-track">
                <span style={{ width: `${pct}%` }} />
              </div>
              <strong className="tabular">
                {expected ? `${inHand} of ${expected} forms in` : 'No forms listed'}
              </strong>
            </div>
          </section>

          <section className="section tax-forms">
            <div className="section-head">
              <h2>Forms</h2>
              <p>Checklist for this filing. Attach or mark a form when it arrives.</p>
            </div>
            {groups.map((group) => {
              const rows = docsOfKind(detail.documents_by_status?.[group.key], 'form')
              if (!rows.length) return null
              return (
                <div key={group.key} className="tax-form-group">
                  <h3>{group.title}</h3>
                  <ul>
                    {rows.map((doc) => (
                      <FormRow
                        key={doc.id}
                        doc={doc}
                        onMarkReceived={markReceived}
                        onAttach={attachFile}
                        attaching={attaching}
                      />
                    ))}
                  </ul>
                </div>
              )
            })}
            {!expected ? (
              <p className="empty">No forms listed for this year.</p>
            ) : null}
            <CollapsedGroup
              title="Supporting"
              count={docsOfKind(detail.documents, 'supporting').length}
            >
              <ul>
                {docsOfKind(detail.documents, 'supporting').map((doc) => (
                  <FormRow
                    key={doc.id}
                    doc={doc}
                    onMarkReceived={markReceived}
                    onAttach={attachFile}
                    attaching={attaching}
                  />
                ))}
              </ul>
            </CollapsedGroup>
            <CollapsedGroup
              title="Filing confirmations"
              count={docsOfKind(detail.documents, 'filing_confirmation').length}
            >
              <ul>
                {docsOfKind(detail.documents, 'filing_confirmation').map((doc) => (
                  <FormRow
                    key={doc.id}
                    doc={doc}
                    onMarkReceived={markReceived}
                    onAttach={attachFile}
                    attaching={attaching}
                  />
                ))}
              </ul>
            </CollapsedGroup>
          </section>

          <section className="section">
            <div className="section-head">
              <h2>What matters this year</h2>
              <p>Flags first. Open a card for the detail.</p>
            </div>
            <div className="tax-matters">
              {detail.exercises?.length ? (
                <MatterCard
                  item={{
                    title: 'ISO exercises · AMT',
                    severity: 'important',
                    amount: detail.bargain_element_total,
                    detail:
                      'Bargain element is (FMV − strike) × shares, totaled below. Held shares stay on Illiquid; this table is the AMT worksheet.',
                  }}
                >
                  <ul className="tax-iso-stack">
                    {detail.exercises.map((row) => (
                      <li key={row.id}>
                        <div>
                          <strong>
                            {formatDay(row.exercised_on)} · {row.grant}
                          </strong>
                          <span className="meta">
                            {Number(row.shares).toLocaleString()} sh ·{' '}
                            {formatMoneyExact(row.strike)} → {formatMoneyExact(row.fmv)}
                          </span>
                        </div>
                        <span className="tabular">{formatMoneyExact(row.bargain_element)}</span>
                      </li>
                    ))}
                    <li className="tax-iso-stack-total">
                      <span>Total bargain element</span>
                      <strong className="tabular">
                        {formatMoneyExact(detail.bargain_element_total)}
                      </strong>
                    </li>
                  </ul>
                  <div className="table-wrap tax-iso-desktop">
                    <table className="tax-iso-table">
                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Grant</th>
                          <th className="num">Shares</th>
                          <th className="num">Strike</th>
                          <th className="num">FMV</th>
                          <th className="num">Bargain</th>
                        </tr>
                      </thead>
                      <tbody>
                        {detail.exercises.map((row) => (
                          <tr key={row.id}>
                            <td>{formatDay(row.exercised_on)}</td>
                            <td>{row.grant}</td>
                            <td className="num tabular">{Number(row.shares).toLocaleString()}</td>
                            <td className="num tabular">{formatMoneyExact(row.strike)}</td>
                            <td className="num tabular">{formatMoneyExact(row.fmv)}</td>
                            <td className="num tabular">{formatMoneyExact(row.bargain_element)}</td>
                          </tr>
                        ))}
                      </tbody>
                      <tfoot>
                        <tr>
                          <td colSpan={5}>Total bargain element</td>
                          <td className="num tabular">
                            {formatMoneyExact(detail.bargain_element_total)}
                          </td>
                        </tr>
                      </tfoot>
                    </table>
                  </div>
                </MatterCard>
              ) : null}
              {(detail.matters || []).map((item) => (
                <MatterCard key={item.id} item={item} />
              ))}
              {!detail.exercises?.length && !(detail.matters || []).length ? (
                <p className="empty">Nothing flagged for this year.</p>
              ) : null}
              <CollapsedGroup title="Resolved" count={(detail.resolved || []).length}>
                <div className="tax-matters tax-resolved">
                  {(detail.resolved || []).map((item) => (
                    <MatterCard key={item.id} item={item} />
                  ))}
                </div>
              </CollapsedGroup>
            </div>
          </section>

          <section className="section">
            <div className="section-head">
              <h2>Open questions</h2>
            </div>
            {(detail.questions || []).length ? (
              <ul className="tax-questions">
                {detail.questions.map((q) => (
                  <li key={q.id}>
                    <strong>{q.title}</strong>
                    {q.detail ? <span className="meta">{q.detail}</span> : null}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="empty">No open questions.</p>
            )}
          </section>
        </>
      ) : null}

      {detail && !isPrep ? (
        <section className="tax-header-card tax-prior">
          <div>
            <p className="tax-eyebrow">{statusLabel(detail.year.status)}</p>
            <h2>Tax year {detail.year.year}</h2>
            <p className="meta">
              {detail.year.filing_method ? `Filed via ${detail.year.filing_method}` : 'Filing method TBD'}
              {detail.year.accepted_date
                ? ` · accepted ${formatDeadline(detail.year.accepted_date)}`
                : detail.year.filed_date
                  ? ` · filed ${formatDeadline(detail.year.filed_date)}`
                  : ''}
            </p>
          </div>
          <p
            className={`tax-refund tabular ${Number(detail.year.refund_or_owed) < 0 ? 'owed' : ''} ${
              detail.year.refund_or_owed_confirmed === false ? 'tax-likely' : ''
            }`}
          >
            {refundCopy(detail.year.refund_or_owed, detail.year.refund_or_owed_confirmed)}
          </p>
        </section>
      ) : null}

      {detail && !isPrep ? (
        <section className="section tax-forms">
          <div className="section-head">
            <h2>Documents</h2>
            <p>Forms on file. Attach or download when a file is stored.</p>
          </div>
          {(detail.documents || []).length ? (
            <ul>
              {detail.documents.map((doc) => (
                <FormRow
                  key={doc.id}
                  doc={doc}
                  onMarkReceived={markReceived}
                  onAttach={attachFile}
                  attaching={attaching}
                />
              ))}
            </ul>
          ) : (
            <p className="empty">No documents stored for this year.</p>
          )}
        </section>
      ) : null}

      <section className="section">
        <button
          type="button"
          className="disclosure-head"
          onClick={() => setArchiveOpen((o) => !o)}
          aria-expanded={archiveOpen}
        >
          <div>
            <h2>Archive</h2>
            <p>Every year on file, with a missing-docs mark when a form is still out.</p>
          </div>
          <span className="disclosure-chevron">{archiveOpen ? '▾' : '▸'}</span>
        </button>
        {archiveOpen ? (
          years.length ? (
            <ol className="tax-archive">
              {years.map((row) => (
                <li key={row.year}>
                  <button type="button" onClick={() => selectYear(row.year)}>
                    <span className="tax-archive-year tabular">{row.year}</span>
                    <span className="tax-archive-copy">
                      <strong>{statusLabel(row.status)}</strong>
                      <span className="meta">
                        {row.filing_method || 'Method TBD'}
                        {' · '}
                        {row.readiness.expected
                          ? `${row.readiness.in_hand}/${row.readiness.expected} forms`
                          : `${row.document_count} docs`}
                        {row.missing_docs ? ' · missing docs' : ''}
                      </span>
                    </span>
                    <span
                      className={`tax-archive-amt tabular ${
                        row.refund_or_owed_confirmed === false ? 'tax-likely' : ''
                      }`}
                    >
                      {row.refund_or_owed == null
                        ? ''
                        : `${row.refund_or_owed_confirmed === false ? 'likely ' : ''}${formatMoney(
                            row.refund_or_owed,
                          )}`}
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          ) : (
            <p className="empty">No prior years yet.</p>
          )
        ) : null}
      </section>
    </div>
  )
}
