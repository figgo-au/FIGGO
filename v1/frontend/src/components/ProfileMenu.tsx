import { useNavigate } from 'react-router-dom'
import { Building2, CalendarDays, ChevronDown, LayoutDashboard, LogOut, MessageSquarePlus } from 'lucide-react'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuLabel,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useBusiness } from '@/lib/queries'
import { useSession, useSignOut } from '@/lib/session'
import { cn } from '@/lib/utils'

// The signed-in owner on the marketing pages: their avatar and business name, opening a
// menu into the app. Replaces the Log in / Get started buttons once someone is signed in.

export const APP_LINKS = [
  { to: '/app', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/app/calendar', label: 'Calendar', icon: CalendarDays },
  { to: '/app/campaign', label: 'New campaign', icon: MessageSquarePlus },
  { to: '/app/business', label: 'Business settings', icon: Building2 },
]

export function useProfile() {
  const session = useSession()
  const signedIn = !!session.data?.signed_in && !session.data.needs_onboarding
  const business = useBusiness({ enabled: signedIn })
  const name = business.data?.profile.name
  return { signedIn, needsOnboarding: !!session.data?.needs_onboarding, name, email: session.data?.email }
}

export function Avatar({ name, className }: { name?: string; className?: string }) {
  return (
    <span aria-hidden className={cn('grid size-8 shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand-bright to-pop text-xs font-semibold text-white', className)}>
      {(name ?? '?').slice(0, 1).toUpperCase()}
    </span>
  )
}

export function ProfileMenu() {
  const navigate = useNavigate()
  const signOut = useSignOut()
  const { name, email } = useProfile()

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className="flex items-center gap-2 rounded-full border border-night-line bg-white/5 py-1 pl-1 pr-3 text-sm text-night-ink outline-none transition-colors hover:bg-white/10 focus-visible:ring-2 focus-visible:ring-brand-bright data-[popup-open]:bg-white/10"
        aria-label={`Account menu for ${name ?? 'your business'}`}>
        <Avatar name={name} className="size-7" />
        <span className="max-w-40 truncate">{name ?? 'Your account'}</span>
        <ChevronDown className="size-4 text-night-muted" aria-hidden />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" sideOffset={8} className="w-60">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="flex items-center gap-3 py-2">
            <Avatar name={name} />
            <span className="min-w-0">
              <span className="block truncate text-sm font-medium text-foreground">{name ?? 'Your business'}</span>
              {email && <span className="block truncate text-xs font-normal text-muted-foreground">{email}</span>}
            </span>
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          {APP_LINKS.map(l => (
            <DropdownMenuItem key={l.to} onClick={() => navigate(l.to)}>
              <l.icon /> {l.label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={() => void signOut()}>
          <LogOut /> Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
