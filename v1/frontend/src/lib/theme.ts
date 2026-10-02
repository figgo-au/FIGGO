import { useCallback, useEffect, useSyncExternalStore } from 'react'

// Same storage key the classic app uses, so a choice made in one carries to the other.
const KEY = 'ct-theme'
export type ThemeChoice = 'light' | 'dark' | 'system'

const media = () => window.matchMedia('(prefers-color-scheme: dark)')
const listeners = new Set<() => void>()

function readChoice(): ThemeChoice {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch {
    return 'system'  // private windows and blocked storage throw; fall back to the OS
  }
}

export function resolvedTheme(choice: ThemeChoice = readChoice()): 'light' | 'dark' {
  return choice === 'system' ? (media().matches ? 'dark' : 'light') : choice
}

// Only the signed-in app is themed. The marketing, sign-in and onboarding pages have one
// fixed look, so they are always drawn light whatever the saved choice.
export function applyTheme() {
  const inApp = window.location.pathname.startsWith('/app')
  document.documentElement.classList.toggle('dark', inApp && resolvedTheme() === 'dark')
}

function subscribe(fn: () => void) {
  listeners.add(fn)
  const m = media()
  const onOs = () => { applyTheme(); fn() }
  m.addEventListener('change', onOs)
  return () => { listeners.delete(fn); m.removeEventListener('change', onOs) }
}

export function useTheme() {
  const choice = useSyncExternalStore(subscribe, readChoice, () => 'system' as ThemeChoice)
  const setChoice = useCallback((next: ThemeChoice) => {
    try {
      if (next === 'system') localStorage.removeItem(KEY)
      else localStorage.setItem(KEY, next)
    } catch { /* the choice just won't persist */ }
    applyTheme()
    listeners.forEach(l => l())
  }, [])
  useEffect(applyTheme, [choice])
  return { choice, resolved: resolvedTheme(choice), setChoice }
}
