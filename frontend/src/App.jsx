import { useCallback, useEffect, useState } from 'react'
import { usePlaidLink } from 'react-plaid-link'
import { api } from './api'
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

export default function App() {
  const [items, setItems] = useState([])
  const [accounts, setAccounts] = useState([])
  const [transactions, setTransactions] = useState([])
  const [netWorth, setNetWorth] = useState(null)
  const [error, setError] = useState(null)
  const [status, setStatus] = useState(null)
  const [syncing, setSyncing] = useState(false)

  const refresh = useCallback(async () => {
    setError(null)
    try {
      const [itemsRes, accountsRes, txnRes, nwRes] = await Promise.all([
        api.listItems(),
        api.listAccounts(),
        api.listTransactions(20),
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
    setError(null)
    try {
      await api.syncItem(itemId)
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSyncing(false)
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
          <a className="btn ghost" href="http://localhost:5001/docs/" target="_blank" rel="noreferrer">
            Docs
          </a>
        </div>
        {status && <p className="status ok">{status}</p>}
        {error && <p className="status err">{error}</p>}
      </header>

      <section className="section">
        <div className="section-head">
          <h2>Net worth</h2>
          <p>From the mart layer after the latest sync.</p>
        </div>
        <div className="networth">
          <div>
            <span className="label">Net</span>
            <strong>{formatMoney(netWorth?.net_worth)}</strong>
          </div>
          <div>
            <span className="label">Assets</span>
            <strong>{formatMoney(netWorth?.assets)}</strong>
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
          <p>Linked Plaid Items and last sync status.</p>
        </div>
        {items.length === 0 ? (
          <p className="empty">No institutions yet — connect one in sandbox to start.</p>
        ) : (
          <ul className="list">
            {items.map((item) => (
              <li key={item.id}>
                <div>
                  <strong>{item.institution_name || 'Institution'}</strong>
                  <span className="meta">
                    {item.status}
                    {item.last_synced_at
                      ? ` · synced ${new Date(item.last_synced_at).toLocaleString()}`
                      : ' · never synced'}
                  </span>
                  {item.error && <span className="meta err">{item.error}</span>}
                </div>
                <button
                  type="button"
                  className="btn small"
                  disabled={syncing}
                  onClick={() => handleSyncOne(item.id)}
                >
                  Sync
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Accounts</h2>
          <p>Normalized vehicles in core.accounts.</p>
        </div>
        {accounts.length === 0 ? (
          <p className="empty">Accounts appear after a successful Link + sync.</p>
        ) : (
          <ul className="list">
            {accounts.map((a) => (
              <li key={a.id}>
                <div>
                  <strong>
                    {a.name}
                    {a.mask ? ` ····${a.mask}` : ''}
                  </strong>
                  <span className="meta">
                    {a.institution_name || '—'} · {a.type}
                    {a.subtype ? ` / ${a.subtype}` : ''}
                  </span>
                </div>
                <strong className="balance">{formatMoney(a.current_balance, a.currency)}</strong>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Recent transactions</h2>
          <p>Latest rows from core.transactions.</p>
        </div>
        {transactions.length === 0 ? (
          <p className="empty">No transactions ingested yet.</p>
        ) : (
          <ul className="list dense">
            {transactions.map((t) => (
              <li key={t.id}>
                <div>
                  <strong>{t.merchant_name || t.name || 'Transaction'}</strong>
                  <span className="meta">{t.date}</span>
                </div>
                <strong className="balance">{formatMoney(t.amount, t.currency || 'USD')}</strong>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
