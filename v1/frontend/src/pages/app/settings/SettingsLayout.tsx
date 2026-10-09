import { NavLink, Outlet } from 'react-router-dom'
import { cn } from '@/lib/utils'

// Settings, one tab per concern. Each tab is its own page with its own header; this only
// draws the tab strip above them.

const SETTINGS_TABS: { to: string; label: string }[] = [
  { to: 'business', label: 'Business & brand' },
  { to: 'team', label: 'Team' },
  { to: 'hours', label: 'Hours & bookings' },
  { to: 'assistant', label: 'AI front desk' },
  { to: 'connections', label: 'Connections' },
  { to: 'languages', label: 'Languages' },
]

export function SettingsLayout() {
  return (
    <div>
      <div className="sticky top-14 z-20 border-b bg-background/85 backdrop-blur lg:top-0">
        <nav aria-label="Settings" className="mx-auto flex max-w-5xl gap-1 overflow-x-auto px-1 sm:px-5">
          {SETTINGS_TABS.map(t => (
            <NavLink key={t.to} to={`/app/settings/${t.to}`}
              className={({ isActive }) => cn('relative shrink-0 px-3 py-3 text-sm transition-colors',
                isActive ? 'font-medium text-foreground after:absolute after:inset-x-2 after:bottom-0 after:h-0.5 after:rounded-full after:bg-brand' : 'text-muted-foreground hover:text-foreground')}>
              {t.label}
            </NavLink>
          ))}
        </nav>
      </div>
      <Outlet />
    </div>
  )
}
