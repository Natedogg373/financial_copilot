import { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { usePlaidLink } from 'react-plaid-link'
import { api, formatClientError } from './api'
import { getBasePath } from './basePath'
import leafWash from './assets/home-leaf-wash.jpg'
import AppNav from './AppNav'
import BudgetPage from './BudgetPage'
import CardOptimizerPage from './CardOptimizerPage'
import FuturePage from './FuturePage'
import IlliquidPanel from './IlliquidPanel'
import SectionBars from './SectionBars'
import SubscriptionsPage from './SubscriptionsPage'
import TaxesPage from './TaxesPage'
import './App.css'

function greetingForNow(date = new Date()) {
  const hour = date.getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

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
  const [openWhenReady, setOpenWhenReady] = useState(false)

  const { open, ready } = usePlaidLink({
    token: linkToken,
    onSuccess: async (public_token, metadata) => {
      try {
        await api.exchangeToken(public_token, metadata)
        setLinkToken(null)
        onSuccess?.()
      } catch (err) {
        if (err.status === 409 && err.data?.action === 'already_linked') {
          const ok = window.confirm(
            `${err.data.error}\n\nCreate a separate connection anyway? This can duplicate accounts.`,
          )
          if (ok) {
            try {
              await api.exchangeToken(public_token, metadata, { confirmNewItem: true })
              setLinkToken(null)
              onSuccess?.()
              return
            } catch (err2) {
              onError?.(err2)
              return
            }
          }
        }
        onError?.(err)
      }
    },
    onExit: (err) => {
      if (err) onError?.(err)
    },
  })

  useEffect(() => {
    if (openWhenReady && ready) {
      open()
      setOpenWhenReady(false)
    }
  }, [openWhenReady, ready, open])

  const handleClick = async () => {
    setLoading(true)
    try {
      const data = await api.createLinkToken()
      setLinkToken(data.link_token)
      setOpenWhenReady(true)
    } catch (err) {
      onError?.(err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <button
      type="button"
      className="btn primary"
      onClick={handleClick}
      disabled={loading}
    >
      {loading ? 'Preparing…' : 'Connect institution'}
    </button>
  )
}

function ReconnectButton({ item, onSuccess, onError, busy }) {
  const [linkToken, setLinkToken] = useState(null)
  const [loading, setLoading] = useState(false)
  const [openWhenReady, setOpenWhenReady] = useState(false)

  const { open, ready } = usePlaidLink({
    token: linkToken,
    onSuccess: async () => {
      try {
        const data = await api.completeReconnect(item.id)
        setLinkToken(null)
        await onSuccess?.(data)
        if (data?.warning || data?.error) {
          onError?.(new Error(data.error || data.detail || data.warning))
        }
      } catch (err) {
        try {
          await onSuccess?.()
        } catch {
          /* still report the reconnect failure */
        }
        onError?.(err)
      }
    },
    onExit: (err) => {
      if (err) onError?.(err)
    },
  })

  useEffect(() => {
    if (openWhenReady && ready) {
      open()
      setOpenWhenReady(false)
    }
  }, [openWhenReady, ready, open])

  const handleClick = async () => {
    setLoading(true)
    try {
      const data = await api.createLinkToken({
        itemId: item.id,
        accountSelection: item.needs_account_selection,
      })
      setLinkToken(data.link_token)
      setOpenWhenReady(true)
    } catch (err) {
      onError?.(err)
    } finally {
      setLoading(false)
    }
  }

  const label = item.needs_account_selection ? 'Add accounts' : 'Reconnect'
  return (
    <button
      type="button"
      className="btn small primary"
      disabled={busy || loading}
      onClick={handleClick}
    >
      {loading ? 'Preparing…' : label}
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

function CardOptimizerTab() {
  const [spendProfile, setSpendProfile] = useState(null)
  const [walletSuggestions, setWalletSuggestions] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const [spend, wallet] = await Promise.all([
          api.cardsSpendProfile(3),
          api.cardsWalletSuggestions(),
        ])
        if (!cancelled) {
          setSpendProfile(spend)
          setWalletSuggestions(wallet)
        }
      } catch (err) {
        if (!cancelled) setError(err.message || 'Failed to load optimizer data')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [refreshKey])

  return (
    <CardOptimizerPage
      spendProfile={spendProfile}
      walletSuggestions={walletSuggestions}
      loading={loading}
      error={error}
      onRefresh={() => setRefreshKey((k) => k + 1)}
    />
  )
}

function SubscriptionsTab() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const result = await api.listRecurring()
        if (!cancelled) setData(result)
      } catch (err) {
        if (!cancelled) setError(err.message || 'Failed to load subscriptions')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [refreshKey])

  return (
    <SubscriptionsPage
      data={data}
      loading={loading}
      error={error}
      onRefresh={() => setRefreshKey((k) => k + 1)}
    />
  )
}

const TAB_ROUTES = {
  home: '/',
  budget: '/budget',
  taxes: '/taxes',
  future: '/future',
  subscriptions: '/subscriptions',
  cards: '/cards',
}

function tabFromPath(pathname) {
  const clean = pathname.replace(/\/+$/, '') || '/'
  if (clean === '/' || clean === '') return 'home'
  const id = clean.replace(/^\//, '').split('/')[0]
  return TAB_ROUTES[id] ? id : 'home'
}

function AppShell() {
  const location = useLocation()
  const navigate = useNavigate()
  const tab = tabFromPath(location.pathname)
  const onNavigate = (id) => navigate(TAB_ROUTES[id] || '/')

  return (
    <div className={`shell ${tab === 'home' ? 'shell-home' : ''}`}>
      <AppNav current={tab} onNavigate={onNavigate} />
      <Routes>
        <Route path="/" element={<HomePage onNavigate={onNavigate} />} />
        <Route path="/budget" element={<BudgetPage />} />
        <Route path="/taxes" element={<TaxesPage />} />
        <Route path="/future" element={<FuturePage />} />
        <Route path="/subscriptions" element={<SubscriptionsTab />} />
        <Route path="/cards" element={<CardOptimizerTab />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  )
}

export default function App() {
  const basename = getBasePath() || undefined
  return (
    <BrowserRouter basename={basename}>
      <AppShell />
    </BrowserRouter>
  )
}

function HomePage({ onNavigate }) {
  const [items, setItems] = useState([])
  const [accounts, setAccounts] = useState([])
  const [transactions, setTransactions] = useState([])
  const [netWorth, setNetWorth] = useState(null)
  const [overview, setOverview] = useState(null)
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
      const [itemsRes, accountsRes, txnRes, nwRes, overviewRes] = await Promise.all([
        api.listItems(),
        api.listAccounts(),
        api.listTransactions(200),
        api.netWorth(),
        api.homeOverview(),
      ])
      setItems(itemsRes.items || [])
      setAccounts(accountsRes.accounts || [])
      setTransactions(txnRes.transactions || [])
      setNetWorth(overviewRes?.net_worth || nwRes.latest)
      setOverview(overviewRes)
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

  const handleDisconnect = async (item, { purge = false } = {}) => {
    const name = item.institution_name || 'this institution'
    if (purge) {
      const ok = window.confirm(
        `Permanently delete stored history for ${name}?\n\nThis cannot be undone. Accounts, transactions, holdings, and balances will be removed from the app.`,
      )
      if (!ok) return
    } else {
      const extra = item.needs_reconnect
        ? '\n\nThis item needs Reconnect, not Disconnect. Disconnecting unlinks it at Plaid and you will not be able to repair this same connection.'
        : ''
      const ok = window.confirm(
        `Disconnect ${name}?${extra}\n\nThis unlinks it at Plaid (frees a connection slot) and hides it from net worth.\nTransaction history is kept.`,
      )
      if (!ok) return
    }

    setBusyItemId(item.id)
    setError(null)
    try {
      const result = await api.disconnectItem(item.id, { purge })
      if (result.error) {
        setError(result.error)
      } else if (result.plaid_error) {
        setStatus(
          purge
            ? `Removed ${name} from the app`
            : `Disconnected ${name} — history kept`,
        )
        setError(
          `Unlinked in the app, but Plaid reported: ${result.plaid_error}. Check the dashboard if the connection still counts.`,
        )
      } else {
        setStatus(
          purge
            ? `Removed stored history for ${name}`
            : `Disconnected ${name} — history kept`,
        )
      }
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusyItemId(null)
    }
  }

  const handleAccountFlag = async (accountId, body) => {
    setError(null)
    try {
      await api.patchAccount(accountId, body)
      await refresh()
    } catch (err) {
      setError(err.message)
    }
  }

  const lastSynced = items
    .map((i) => i.last_synced_at)
    .filter(Boolean)
    .sort()
    .at(-1)

  const guidedActions = [
    items.length === 0
      ? {
          id: 'connect',
          title: 'Connect an institution',
          detail: 'Link a bank or brokerage through Plaid to start your calm overview.',
          icon: 'link',
          cta: 'connect',
        }
      : {
          id: 'sync',
          title: syncing ? 'Syncing balances…' : 'Refresh your balances',
          detail: lastSynced
            ? `Last synced ${new Date(lastSynced).toLocaleString()}.`
            : 'Pull the latest balances and transactions.',
          icon: 'sync',
          cta: 'sync',
          disabled: syncing,
        },
    {
      id: 'subs',
      title: 'Review subscriptions',
      detail: 'Spot recurring charges and decide what still earns its keep.',
      icon: 'subs',
      cta: () => onNavigate('subscriptions'),
    },
    {
      id: 'cards',
      title: 'Optimize card rewards',
      detail: 'Match spend categories to the cards that pay you back.',
      icon: 'cards',
      cta: () => onNavigate('cards'),
    },
  ]

  const exploreItems = [
    {
      id: 'budget',
      label: 'Budget tracker',
      detail: 'Monthly spend by category vs your goals.',
      meta: 'This month',
      tab: 'budget',
    },
    {
      id: 'taxes',
      label: 'Taxes',
      detail: 'This year’s forms, then a quiet archive of prior filings.',
      meta: 'Filing',
      tab: 'taxes',
    },
    {
      id: 'future',
      label: 'Financial future',
      detail: 'Project liquid and retirement paths forward.',
      meta: 'Forecast',
      tab: 'future',
    },
    {
      id: 'subscriptions',
      label: 'Subscriptions',
      detail: 'Recurring spend, surfaced from transactions.',
      meta: `${transactions.length ? 'From your history' : 'After sync'}`,
      tab: 'subscriptions',
    },
    {
      id: 'cards',
      label: 'Card optimizer',
      detail: 'Wallet suggestions from your spend profile.',
      meta: 'Rewards',
      tab: 'cards',
    },
  ]

  return (
    <div className="home-dashboard">
      <div className="home-hero-band">
        <div
          className="home-leaf-wash"
          style={{ backgroundImage: `url(${leafWash})` }}
          aria-hidden="true"
        />
        <div className="home-hero-inner">
          <header className="home-hero">
            <p className="home-kicker">{greetingForNow()}</p>
            <h1>
              {items.length === 0 ? 'Start with a clear picture.' : "Here's where you stand."}
            </h1>
            <p className="lede">
              {items.length === 0
                ? 'Connect an institution when you are ready — balances, subscriptions, and rewards stay in one calm place.'
                : `${items.length} institution${items.length === 1 ? '' : 's'} · ${accounts.length} account${accounts.length === 1 ? '' : 's'} linked. Take a breath, then choose what to look at next.`}
            </p>
            <div className="actions">
              <ConnectButton onSuccess={refresh} onError={(e) => setError(formatClientError(e))} />
              <button
                type="button"
                className="btn ghost"
                onClick={handleSyncAll}
                disabled={syncing || !items.length}
              >
                {syncing ? 'Syncing…' : 'Sync all'}
              </button>
            </div>
            {status && <p className="status ok">{status}</p>}
            {error && <p className="status err">{error}</p>}
            {items.some((i) => i.needs_reconnect) && (
              <p className="reconnect-banner" role="status">
                {items.filter((i) => i.needs_reconnect).length === 1
                  ? '1 institution needs you to sign in again. Use Reconnect — accounts and history stay put.'
                  : `${items.filter((i) => i.needs_reconnect).length} institutions need you to sign in again. Use Reconnect — accounts and history stay put.`}
              </p>
            )}
          </header>

          <section className="overview-card" aria-label="Net worth overview">
            <div className="overview-primary">
              <span className="label">Net worth</span>
              <strong>{formatMoney(netWorth?.net_worth)}</strong>
              <span className="overview-note">
                {netWorth
                  ? 'Plaid balances plus held illiquid shares at FMV. Unexercised options are not counted.'
                  : 'Appears after you sync institutions or add an illiquid asset'}
              </span>
            </div>
            <div className="overview-metrics">
              <div>
                <span className="label">Cash</span>
                <strong>{formatMoney(netWorth?.cash ?? netWorth?.liquid_assets)}</strong>
              </div>
              <div>
                <span className="label">Investments</span>
                <strong>{formatMoney(netWorth?.investments)}</strong>
              </div>
              <div>
                <span className="label">Retirement</span>
                <strong>{formatMoney(netWorth?.retirement_assets)}</strong>
              </div>
              <div>
                <span className="label">Illiquid</span>
                <strong>{formatMoney(netWorth?.illiquid_assets)}</strong>
              </div>
              <div>
                <span className="label">Liabilities</span>
                <strong>{formatMoney(netWorth?.liabilities)}</strong>
              </div>
            </div>
          </section>
        </div>
      </div>

      <div className="home-body">
        <div className="home-main">
          {overview?.duplicates?.length > 0 && (
            <section className="home-panel duplicate-banner" aria-label="Possible duplicate accounts">
              <div className="panel-head">
                <h2>Possible duplicate accounts</h2>
                <p>
                  Same mask and a similar name showed up on another institution. They are left
                  out of totals until you hide the copy or keep both.
                </p>
              </div>
              <ul className="duplicate-list">
                {overview.duplicates.map((dup) => (
                  <li key={dup.account_id}>
                    <div>
                      <strong>
                        {dup.name}
                        {dup.mask ? ` ····${dup.mask}` : ''}
                      </strong>
                      <span className="meta">
                        on {dup.institution_name || 'this item'}
                        {dup.original?.name
                          ? ` · looks like ${dup.original.name} at ${dup.original.institution_name || 'another item'}`
                          : ''}
                      </span>
                    </div>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="btn small"
                        onClick={() => handleAccountFlag(dup.account_id, { is_hidden: true })}
                      >
                        Hide copy
                      </button>
                      <button
                        type="button"
                        className="btn small"
                        onClick={() => handleAccountFlag(dup.account_id, { keep_duplicate: true })}
                      >
                        Keep both
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {overview?.sections && (
            <section className="home-panel" aria-label="Asset and liability breakdown">
              <div className="panel-head">
                <h2>Asset and Liability Breakdown</h2>
                <p>Hover a bar for account, institution, amount, and share of that section.</p>
              </div>
              <div className="section-bars-grid">
                <SectionBars section={overview.sections.cash} note="Checking, savings, cash." />
                <SectionBars
                  section={overview.sections.investments}
                  note="Taxable brokerage. Expand an account for holdings."
                />
                <SectionBars
                  section={overview.sections.retirement}
                  note="401k and other retirement accounts. Expand for holdings."
                />
                <SectionBars
                  section={overview.sections.illiquid}
                  note="Held private shares and other manual marks only."
                />
                <SectionBars
                  section={overview.sections.liabilities}
                  tone="liability"
                  note="What you owe."
                />
              </div>
            </section>
          )}

          <IlliquidPanel
            data={overview?.illiquid}
            onChange={() => refresh()}
            onError={(message) => setError(message)}
          />

          <section className="home-panel">
            <div className="panel-head">
              <h2>Today&apos;s guided actions</h2>
            </div>
            <ul className="action-list">
              {guidedActions.map((action) => (
                <li key={action.id}>
                  {action.cta === 'connect' ? (
                    <div className="action-card action-card-static">
                      <span className={`action-icon action-icon-${action.icon}`} aria-hidden="true" />
                      <span className="action-copy">
                        <strong>{action.title}</strong>
                        <span>{action.detail}</span>
                      </span>
                      <ConnectButton
                        onSuccess={refresh}
                        onError={(e) => setError(formatClientError(e))}
                      />
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="action-card"
                      disabled={action.disabled}
                      onClick={() => {
                        if (action.cta === 'sync') handleSyncAll()
                        else if (typeof action.cta === 'function') action.cta()
                      }}
                    >
                      <span className={`action-icon action-icon-${action.icon}`} aria-hidden="true" />
                      <span className="action-copy">
                        <strong>{action.title}</strong>
                        <span>{action.detail}</span>
                      </span>
                      <span className="action-arrow" aria-hidden="true">
                        →
                      </span>
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>

          <section className="home-panel">
            <div className="panel-head">
              <h2>Institutions</h2>
              <p>Expand for accounts and recent transactions.</p>
            </div>
            {items.length === 0 ? (
              <p className="empty">No institutions yet — connect one to start.</p>
            ) : (
              <ul className="institution-list">
                {items.map((item) => {
                  const itemAccounts = accountsByItem.get(item.id) || []
                  const itemOpen = openItems.has(item.id)
                  const itemTxnIds = itemAccounts.map((a) => a.id)
                  const itemTxns = transactions
                    .filter((t) => itemTxnIds.includes(t.account_id))
                    .slice(0, 25)
                  const txnsOpen = openTxnPanels.has(item.id)

                  return (
                    <li
                      key={item.id}
                      className={`institution${item.needs_reconnect ? ' needs-reconnect' : ''}${item.status === 'disconnected' ? ' disconnected' : ''}`}
                    >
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
                              {item.status === 'disconnected'
                                ? 'disconnected · history kept'
                                : item.status}
                              {item.last_synced_at
                                ? ` · synced ${new Date(item.last_synced_at).toLocaleString()}`
                                : ' · never synced'}
                            </span>
                            {item.error && <span className="meta err">{item.error}</span>}
                          </span>
                        </button>
                        <div className="row-actions">
                          {item.needs_reconnect && (
                            <ReconnectButton
                              item={item}
                              busy={busyItemId === item.id}
                              onSuccess={refresh}
                              onError={(e) => setError(formatClientError(e))}
                            />
                          )}
                          {item.status !== 'disconnected' && (
                            <button
                              type="button"
                              className="btn small"
                              disabled={syncing || busyItemId === item.id}
                              onClick={() => handleSyncOne(item.id)}
                            >
                              Sync
                            </button>
                          )}
                          {item.status === 'disconnected' ? (
                            <button
                              type="button"
                              className="btn small danger"
                              disabled={busyItemId === item.id}
                              onClick={() => handleDisconnect(item, { purge: true })}
                            >
                              Remove history
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="btn small danger"
                              disabled={busyItemId === item.id}
                              onClick={() => handleDisconnect(item)}
                            >
                              Disconnect
                            </button>
                          )}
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
                                  <li
                                    key={a.id}
                                    className={`account-block${a.is_hidden ? ' is-hidden' : ''}${a.suspected_duplicate ? ' is-duplicate' : ''}`}
                                  >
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
                                          {a.is_hidden ? ' (hidden)' : ''}
                                          {a.suspected_duplicate ? ' (possible duplicate)' : ''}
                                        </strong>
                                        <span className="meta">
                                          {a.type}
                                          {a.subtype ? ` / ${a.subtype}` : ''}
                                          {a.counted ? '' : ' · excluded from totals'}
                                          {acctTxns.length
                                            ? ` · ${acctTxns.length} recent txn${acctTxns.length === 1 ? '' : 's'}`
                                            : ''}
                                        </span>
                                      </span>
                                      <strong className="balance">
                                        {formatMoney(a.current_balance, a.currency)}
                                      </strong>
                                    </button>
                                    {acctOpen && (
                                      <div className="account-txns">
                                        <div className="account-flag-row">
                                          <button
                                            type="button"
                                            className="btn small"
                                            onClick={() =>
                                              handleAccountFlag(a.id, { is_hidden: !a.is_hidden })
                                            }
                                          >
                                            {a.is_hidden ? 'Show in totals' : 'Hide from totals'}
                                          </button>
                                          {a.suspected_duplicate && (
                                            <button
                                              type="button"
                                              className="btn small"
                                              onClick={() =>
                                                handleAccountFlag(a.id, { keep_duplicate: true })
                                              }
                                            >
                                              Keep this copy
                                            </button>
                                          )}
                                        </div>
                                        {acctTxns.length === 0 ? (
                                          <p className="empty nested">
                                            No recent transactions for this account.
                                          </p>
                                        ) : (
                                          <ul className="list dense">
                                            {acctTxns.map((t) => (
                                              <li key={t.id}>
                                                <div>
                                                  <strong>
                                                    {t.merchant_name || t.name || 'Transaction'}
                                                  </strong>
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
                                        <strong>
                                          {t.merchant_name || t.name || 'Transaction'}
                                        </strong>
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

        <aside className="home-aside">
          <div className="panel-head">
            <h2>Explore</h2>
            <p>Jump into the tools built around your data.</p>
          </div>
          <ul className="explore-list">
            {exploreItems.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  className="explore-card"
                  onClick={() => onNavigate(item.tab)}
                >
                  <span className="explore-meta">{item.meta}</span>
                  <strong>{item.label}</strong>
                  <span className="explore-detail">{item.detail}</span>
                </button>
              </li>
            ))}
          </ul>
        </aside>
      </div>
    </div>
  )
}
