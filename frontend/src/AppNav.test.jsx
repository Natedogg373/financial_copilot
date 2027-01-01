import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AppNav, { PORTFOLIO_URL } from './AppNav'

afterEach(() => {
  cleanup()
})

describe('AppNav', () => {
  it('renders a same-tab Portfolio link at the start of the header', () => {
    render(<AppNav current="home" onNavigate={() => {}} />)

    const link = screen.getByRole('link', { name: /portfolio/i })
    expect(link).toHaveAttribute('href', '/')
    expect(PORTFOLIO_URL).toBe('/')
    expect(link).toHaveAttribute('href', PORTFOLIO_URL)
    expect(link.getAttribute('target')).toBeNull()
    expect(link.textContent).toContain('← Portfolio')
  })

  it('marks the current section with aria-current="page"', () => {
    render(<AppNav current="budget" onNavigate={() => {}} />)

    const desktopNav = document.querySelector('.topnav-tabs')
    const active = within(desktopNav).getByRole('button', { name: 'Budget' })
    expect(active).toHaveAttribute('aria-current', 'page')
    expect(active.className).toContain('active')

    const home = within(desktopNav).getByRole('button', { name: 'Home' })
    expect(home).not.toHaveAttribute('aria-current')
  })

  it('navigates home from the brand control', () => {
    const onNavigate = vi.fn()
    render(<AppNav current="cards" onNavigate={onNavigate} />)

    fireEvent.click(screen.getByRole('button', { name: 'Financial Copilot home' }))
    expect(onNavigate).toHaveBeenCalledWith('home')
  })

  it('includes Taxes in the section list', () => {
    render(<AppNav current="taxes" onNavigate={() => {}} />)

    const desktopNav = document.querySelector('.topnav-tabs')
    const taxes = within(desktopNav).getByRole('button', { name: 'Taxes' })
    expect(taxes).toHaveAttribute('aria-current', 'page')
  })

  it('exposes a compact menu with the same sections', () => {
    const onNavigate = vi.fn()
    render(<AppNav current="home" onNavigate={onNavigate} />)

    const toggle = screen.getByRole('button', { name: 'Menu' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')

    fireEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')

    const menu = document.getElementById(toggle.getAttribute('aria-controls'))
    expect(menu).not.toBeNull()
    fireEvent.click(within(menu).getByRole('button', { name: 'Subscriptions' }))
    expect(onNavigate).toHaveBeenCalledWith('subscriptions')
  })
})
