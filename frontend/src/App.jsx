import { useCallback, useEffect, useState } from 'react'
import { usePlaidLink } from 'react-plaid-link'
import { api } from './api'
import FuturePage from './FuturePage'
import './App.css'

function formatMoney(value, currency = 'USD') {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    maximumFractionDigits: 2,
  }).format(Number(value))
}

function ConnectButton({ onSuccess, onError }) {
  const [linkToken, setLinkToken] = useState(null)
  const [loading, setLoading] = useState(false)

  const fetchToken = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.createLinkToken()
      setLinkToken(data.link_token)
    } catch (err) {
      onError?.(err)
    } finally {
      setLoading(false)
    }
  }, [onError])

  useEffect(() => {
    fetchToken()
  }, [fetchToken])

  const { open, ready } = usePlaidLink({
    token: linkToken,
    onSuccess: async (public_token, metadata) => {
      try {
        await api.exchangeToken(public_token, metadata)
        onSuccess?.()
        fetchToken()
      } catch (err) {
        onError?.(err)
      }
    },
    onExit: (err) => {
      if (err) onError?.(err)
    },
  })

  return (
    <button
      type="button"
      className="btn primary"
      onClick={() => open()}
      disabled={!ready || loading || !linkToken}
    >
      {loading ? 'Preparing…' : 'Connect institution'}
    </button>
  )
}

function toggleId(set, id) {
  set((prev) => {
    const next = new Set(prev)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    return next
  })
}

export default function App() {
  const [tab, setTab] = useState('home')

  return (
    <div className="shell">
      <nav className="topnav">
        <span className="topnav-brand">Financial Copilot</span>
        <div className="topnav-tabs">
          <button
            type="button"
            className={`topnav-tab ${tab === 'home' ? 'active' : ''}`}
            onClick={() => setTab('home')}
          >
            Home
          </button>
          <button
            type="button"
            className={`topnav-tab ${tab === 'future' ? 'active' : ''}`}
            onClick={() => setTab('future')}
          >
            Financial future
          </button>
        </div>
      </nav>
      {tab === 'home' ? <HomePage /> : <FuturePage />}
    </div>
  )
}

function HomePage() {
  const [items, setItems] = useState([])
  const [accounts, setAccounts] = useState([])
  const [transactions, setTransactions] = useState([])
  const [netWorth, setNetWorth] = useState(null)
  const [error, setError] = useState(null)
  const [status, setStatus] = useState(null)
  const [syncing, setSyncing] = useState(false)
  const [busyItemId, setBusyItemId] = useState(null)
  const [openItems, setOpenItems] = useState(() => new Set())
  const [openAccounts, setOpenAccounts] = useState(() => new Set())
  const [openTxnPanels, setOpenTxnPanels] = useState(() => new Set())

  const accountsByItem = new Map()
  for (const acct of accounts) {
    if (!accountsByItem.has(acct.item_id)) accountsByItem.set(acct.item_id, [])
    accountsByItem.get(acct.item_id).push(acct)
  }

  const txnsByAccount = new Map()
  for (const txn of transactions) {
    if (!txnsByAccount.has(txn.account_id)) txnsByAccount.set(txn.account_id, [])
    txnsByAccount.get(txn.account_id).push(txn)
  }

  const refresh = useCallback(async () => {
    setError(null)
    try {
      const [itemsRes, accountsRes, txnRes, nwRes] = await Promise.all([
        api.listItems(),
        api.listAccounts(),
        api.listTransactions(200),
        api.netWorth(),
      ])
      setItems(itemsRes.items || [])
      setAccounts(accountsRes.accounts || [])
      setTransactions(txnRes.transactions || [])
      setNetWorth(nwRes.latest)
      setStatus('Connected to API')
    } catch (err) {
      setError(err.data?.hint || err.message)
      setStatus(null)
    }
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const handleSyncAll = async () => {
    setSyncing(true)
    setError(null)
    try {
      await api.syncAll()
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSyncing(false)
    }
  }

  const handleSyncOne = async (itemId) => {
    setSyncing(true)
    setBusyItemId(itemId)
    setError(null)
    try {
      await api.syncItem(itemId)
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSyncing(false)
      setBusyItemId(null)
    }
  }

  const handleDisconnect = async (item) => {
    const name = item.institution_name || 'this institution'
    const ok = window.confirm(
      `Disconnect ${name}?\n\nThis removes the connection at Plaid (frees a slot) and deletes its accounts, transactions, and balances from the app.`,
    )
    if (!ok) return

    setBusyItemId(item.id)
    setError(null)
    try {
      const result = await api.disconnectItem(item.id)
      setItems((prev) => prev.filter((i) => i.id !== item.id))
      setAccounts((prev) => prev.filter((a) => a.item_id !== item.id))
      setTransactions([])
      setNetWorth(null)
      setOpenItems((prev) => {
        const next = new Set(prev)
        next.delete(item.id)
        return next
      })
      if (result.plaid_error) {
        setError(
          `Removed from the app, but Plaid reported: ${result.plaid_error}. Check the dashboard if the connection still counts.`,
        )
      } else {
        setStatus(`Disconnected ${name}`)
      }
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusyItemId(null)
    }
  }

  return (
    <div className="page">
      <header className="hero">
        <p className="brand">Financial Copilot</p>
        <h1>Your accounts, structured.</h1>
        <p className="lede">
          Link institutions through Plaid, ingest into Postgres, and query
          analysis-ready datamarts.
        </p>
        <div className="actions">
          <ConnectButton onSuccess={refresh} onError={(e) => setError(e.message || String(e))} />
          <button type="button" className="btn ghost" onClick={handleSyncAll} disabled={syncing || !items.length}>
            {syncing ? 'Syncing…' : 'Sync all'}
          </button>
        </div>
        {status && <p className="status ok">{status}</p>}
        {error && <p className="status err">{error}</p>}
      </header>

      <section className="section">
        <div className="section-head">
          <h2>Net worth</h2>
          <p>Assets split into liquid vs retirement; from the mart layer after sync.</p>
        </div>
        <div className="networth">
          <div>
            <span className="label">Net</span>
            <strong>{formatMoney(netWorth?.net_worth)}</strong>
          </div>
          <div>
            <span className="label">Liquid</span>
            <strong>{formatMoney(netWorth?.liquid_assets)}</strong>
          </div>
          <div>
            <span className="label">Retirement</span>
            <strong>{formatMoney(netWorth?.retirement_assets)}</strong>
          </div>
          <div>
            <span className="label">Liabilities</span>
            <strong>{formatMoney(netWorth?.liabilities)}</strong>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Institutions</h2>
          <p>Expand an institution for its accounts and recent transactions.</p>
        </div>
        {items.length === 0 ? (
          <p className="empty">No institutions yet — connect one to start.</p>
        ) : (
          <ul className="institution-list">
            {items.map((item) => {
              const itemAccounts = accountsByItem.get(item.id) || []
              const itemOpen = openItems.has(item.id)
              const itemTxnIds = itemAccounts.map((a) => a.id)
              const itemTxns = transactions.filter((t) => itemTxnIds.includes(t.account_id)).slice(0, 25)
              const txnsOpen = openTxnPanels.has(item.id)

              return (
                <li key={item.id} className="institution">
                  <div className="institution-row">
                    <button
                      type="button"
                      className="disclosure"
                      aria-expanded={itemOpen}
                      onClick={() => toggleId(setOpenItems, item.id)}
                    >
                      <span className={`chevron ${itemOpen ? 'open' : ''}`} aria-hidden>
                        ▸
                      </span>
                      <span className="disclosure-copy">
                        <strong>{item.institution_name || 'Institution'}</strong>
                        <span className="meta">
                          {itemAccounts.length} account{itemAccounts.length === 1 ? '' : 's'}
                          {' · '}
                          {item.status}
                          {item.last_synced_at
                            ? ` · synced ${new Date(item.last_synced_at).toLocaleString()}`
                            : ' · never synced'}
                        </span>
                        {item.error && <span className="meta err">{item.error}</span>}
                      </span>
                    </button>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="btn small"
                        disabled={syncing || busyItemId === item.id}
                        onClick={() => handleSyncOne(item.id)}
                      >
                        Sync
                      </button>
                      <button
                        type="button"
                        className="btn small danger"
                        disabled={busyItemId === item.id}
                        onClick={() => handleDisconnect(item)}
                      >
                        Disconnect
                      </button>
                    </div>
                  </div>

                  {itemOpen && (
                    <div className="institution-body">
                      <p className="panel-label">Accounts</p>
                      {itemAccounts.length === 0 ? (
                        <p className="empty nested">No accounts synced yet.</p>
                      ) : (
                        <ul className="nested-list">
                          {itemAccounts.map((a) => {
                            const acctOpen = openAccounts.has(a.id)
                            const acctTxns = (txnsByAccount.get(a.id) || []).slice(0, 10)
                            return (
                              <li key={a.id} className="account-block">
                                <button
                                  type="button"
                                  className="disclosure account-disclosure"
                                  aria-expanded={acctOpen}
                                  onClick={() => toggleId(setOpenAccounts, a.id)}
                                >
                                  <span className={`chevron ${acctOpen ? 'open' : ''}`} aria-hidden>
                                    ▸
                                  </span>
                                  <span className="disclosure-copy">
                                    <strong>
                                      {a.name}
                                      {a.mask ? ` ····${a.mask}` : ''}
                                    </strong>
                                    <span className="meta">
                                      {a.type}
                                      {a.subtype ? ` / ${a.subtype}` : ''}
                                      {acctTxns.length ? ` · ${acctTxns.length} recent txn${acctTxns.length === 1 ? '' : 's'}` : ''}
                                    </span>
                                  </span>
                                  <strong className="balance">
                                    {formatMoney(a.current_balance, a.currency)}
                                  </strong>
                                </button>
                                {acctOpen && (
                                  <div className="account-txns">
                                    {acctTxns.length === 0 ? (
                                      <p className="empty nested">No recent transactions for this account.</p>
                                    ) : (
                                      <ul className="list dense">
                                        {acctTxns.map((t) => (
                                          <li key={t.id}>
                                            <div>
                                              <strong>{t.merchant_name || t.name || 'Transaction'}</strong>
                                              <span className="meta">{t.date}</span>
                                            </div>
                                            <strong className="balance">
                                              {formatMoney(t.amount, t.currency || 'USD')}
                                            </strong>
                                          </li>
                                        ))}
                                      </ul>
                                    )}
                                  </div>
                                )}
                              </li>
                            )
                          })}
                        </ul>
                      )}

                      <button
                        type="button"
                        className="disclosure panel-toggle"
                        aria-expanded={txnsOpen}
                        onClick={() => toggleId(setOpenTxnPanels, item.id)}
                      >
                        <span className={`chevron ${txnsOpen ? 'open' : ''}`} aria-hidden>
                          ▸
                        </span>
                        <span className="disclosure-copy">
                          <strong>Recent transactions</strong>
                          <span className="meta">
                            {itemTxns.length} shown across this institution
                          </span>
                        </span>
                      </button>
                      {txnsOpen && (
                        <div className="institution-txns">
                          {itemTxns.length === 0 ? (
                            <p className="empty nested">No transactions ingested yet.</p>
                          ) : (
                            <ul className="list dense">
                              {itemTxns.map((t) => (
                                <li key={t.id}>
                                  <div>
                                    <strong>{t.merchant_name || t.name || 'Transaction'}</strong>
                                    <span className="meta">{t.date}</span>
                                  </div>
                                  <strong className="balance">
                                    {formatMoney(t.amount, t.currency || 'USD')}
                                  </strong>
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </section>
    </div>
  )
}
