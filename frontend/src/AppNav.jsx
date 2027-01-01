import { useEffect, useId, useRef, useState } from 'react'
import { PORTFOLIO_URL } from './basePath'

export { PORTFOLIO_URL }

export const APP_TABS = [
  { id: 'home', label: 'Home' },
  { id: 'budget', label: 'Budget' },
  { id: 'taxes', label: 'Taxes' },
  { id: 'future', label: 'Financial future' },
  { id: 'subscriptions', label: 'Subscriptions' },
  { id: 'cards', label: 'Card optimizer' },
]

function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="currentColor"
        d="M12.2 2.4c.4 2.8-.2 5.2-1.6 7.2 2.1-.5 4-.2 5.6 1.1-1.8 2.6-4.4 4.2-7.4 4.6.6 2.2.4 4.2-.4 6.1-3.1-2.1-4.8-5.4-4.6-9.1.2-3.2 1.8-6.1 4.4-8.2 1.2-.9 2.6-1.5 4-1.7z"
      />
    </svg>
  )
}

function TabButton({ tab, current, onNavigate, onSelect }) {
  const isActive = current === tab.id
  return (
    <button
      type="button"
      className={`topnav-tab ${isActive ? 'active' : ''}`}
      aria-current={isActive ? 'page' : undefined}
      onClick={() => {
        onNavigate(tab.id)
        onSelect?.()
      }}
    >
      {tab.label}
    </button>
  )
}

export default function AppNav({ current, onNavigate }) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menuId = useId()
  const menuRef = useRef(null)
  const toggleRef = useRef(null)

  useEffect(() => {
    setMenuOpen(false)
  }, [current])

  useEffect(() => {
    if (!menuOpen) return undefined

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        setMenuOpen(false)
        toggleRef.current?.focus()
      }
    }

    const onPointerDown = (event) => {
      if (
        menuRef.current &&
        !menuRef.current.contains(event.target) &&
        toggleRef.current &&
        !toggleRef.current.contains(event.target)
      ) {
        setMenuOpen(false)
      }
    }

    document.addEventListener('keydown', onKeyDown)
    document.addEventListener('pointerdown', onPointerDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.removeEventListener('pointerdown', onPointerDown)
    }
  }, [menuOpen])

  return (
    <header className="topnav">
      <div className="topnav-start">
        <a className="portfolio-link" href={PORTFOLIO_URL}>
          ← Portfolio
        </a>
        <button
          type="button"
          className="topnav-brand"
          onClick={() => onNavigate('home')}
          aria-current={current === 'home' ? 'page' : undefined}
          aria-label="Financial Copilot home"
        >
          <BrandMark />
          <span className="topnav-brand-text">Financial Copilot</span>
        </button>
      </div>

      <nav className="topnav-tabs" aria-label="App sections">
        {APP_TABS.map((tab) => (
          <TabButton key={tab.id} tab={tab} current={current} onNavigate={onNavigate} />
        ))}
      </nav>

      <div className="topnav-mobile">
        <button
          ref={toggleRef}
          type="button"
          className="topnav-menu-toggle"
          aria-expanded={menuOpen}
          aria-controls={menuId}
          onClick={() => setMenuOpen((open) => !open)}
        >
          Menu
        </button>
        {menuOpen && (
          <nav
            ref={menuRef}
            id={menuId}
            className="topnav-menu"
            aria-label="App sections"
          >
            {APP_TABS.map((tab) => (
              <TabButton
                key={tab.id}
                tab={tab}
                current={current}
                onNavigate={onNavigate}
                onSelect={() => setMenuOpen(false)}
              />
            ))}
          </nav>
        )}
      </div>
    </header>
  )
}
