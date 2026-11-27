import { useCallback, useLayoutEffect, useState } from 'react'

// Light or dark, for the app behind login (DESIGN.md, "Dark theme"). The person picks
// Light, Dark or Match device in the sidebar; the choice is kept in this browser only.
// The landing, sign-up and log-in pages always stay light: the app frame switches the
// theme on when it opens and off when it closes.

export type ThemeChoice = 'light' | 'dark' | 'system'
export const THEME_KEY = 'figgo-theme'
const CHOICES: ThemeChoice[] = ['light', 'dark', 'system']

// What was chosen before, or "Match device" if nothing was (or storage is blocked).
export function readChoice(storage: Pick<Storage, 'getItem'> | undefined): ThemeChoice {
  try {
    const saved = storage?.getItem(THEME_KEY)
    return CHOICES.includes(saved as ThemeChoice) ? (saved as ThemeChoice) : 'system'
  } catch {
    return 'system'
  }
}

export function isDark(choice: ThemeChoice, deviceIsDark: boolean): boolean {
  return choice === 'dark' || (choice === 'system' && deviceIsDark)
}

const deviceQuery = () =>
  typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null
const storage = () => { try { return window.localStorage } catch { return undefined } }

// Used by the app frame: applies the choice while the frame is open, follows the device
// when the choice is "Match device", and puts the page back to light when it closes.
export function useAppTheme(): [ThemeChoice, (choice: ThemeChoice) => void] {
  const [choice, setChoiceState] = useState<ThemeChoice>(() => readChoice(storage()))

  // Switched on before the first paint, so a dark page never flashes light; switched off
  // when the frame closes, in the same layout effect. The frame now stays open while the
  // person moves between the app's pages (a layout route, App.tsx), so this runs only on
  // entering and leaving the app. The order still matters if a frame is ever closed and
  // another opened in one update: layout-effect clean-ups all run before the new layout
  // effects, so the old "off" comes first and the new "on" wins. (A plain useEffect
  // clean-up runs after the new frame has switched dark on, and turns it back off: the bug
  // Kalam found on 7 Nov, when every page drew its own frame.)
  useLayoutEffect(() => {
    const root = document.documentElement
    const query = deviceQuery()
    const apply = () => root.classList.toggle('dark', isDark(choice, !!query?.matches))
    apply()
    query?.addEventListener('change', apply)
    return () => {
      query?.removeEventListener('change', apply)
      root.classList.remove('dark')
    }
  }, [choice])

  const setChoice = useCallback((next: ThemeChoice) => {
    setChoiceState(next)
    try { storage()?.setItem(THEME_KEY, next) } catch { /* private window: this visit only */ }
  }, [])

  return [choice, setChoice]
}
