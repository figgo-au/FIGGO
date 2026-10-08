import { Popover } from '@base-ui/react/popover'
import { useNavigate } from 'react-router-dom'
import { Bell, CheckCheck } from 'lucide-react'
import { activityIcon, ago, linkFor } from '@/lib/crm/format'
import { api } from '@/lib/api'
import { useCrmMutation, useNotifications } from '@/lib/crm/api'
import { cn } from '@/lib/utils'

// The bell: things the owner should act on (a lead asked for a person, a booking was made,
// a reel enquiry came in). Clicking one opens what it's about and marks it read.

export function NotificationBell({ onDark = false }: { onDark?: boolean }) {
  const q = useNotifications()
  const navigate = useNavigate()
  const unread = q.data?.unread ?? 0
  const readOne = useCrmMutation((id: string) => api(`/api/notifications/${id}/read`, { method: 'POST' }))
  const readAll = useCrmMutation(() => api('/api/notifications/read-all', { method: 'POST' }))

  return (
    <Popover.Root>
      <Popover.Trigger aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
        className={cn('relative inline-flex size-9 items-center justify-center rounded-md transition-colors',
          onDark ? 'text-night-muted hover:bg-white/10 hover:text-night-ink' : 'hover:bg-accent')}>
        <Bell className="size-4" />
        {unread > 0 && (
          <span className="absolute right-1 top-1 grid min-w-4 place-items-center rounded-full bg-pop px-1 text-[10px] font-semibold leading-4 text-pop-ink animate-in zoom-in-50">
            {unread > 9 ? '9+' : unread}
          </span>
        )}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner sideOffset={8} align="start" className="z-50">
          <Popover.Popup className="w-[min(22rem,calc(100vw-2rem))] origin-[var(--transform-origin)] rounded-xl border bg-popover text-popover-foreground shadow-2xl outline-none transition-[transform,scale,opacity] data-ending-style:scale-95 data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0">
            <div className="flex items-center justify-between border-b px-4 py-3">
              <Popover.Title className="text-sm font-semibold">Notifications</Popover.Title>
              {unread > 0 && (
                <button onClick={() => readAll.mutate()} className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
                  <CheckCheck className="size-3.5" />Mark all read
                </button>
              )}
            </div>
            <ul className="max-h-[60vh] overflow-y-auto py-1">
              {!q.data?.notifications.length && <li className="px-4 py-8 text-center text-sm text-muted-foreground">Nothing yet. New enquiries and bookings show up here.</li>}
              {q.data?.notifications.map(n => {
                const Icon = activityIcon(n.kind)
                const to = linkFor(n)
                return (
                  <li key={n.id}>
                    <Popover.Close render={<button />} onClick={() => { if (!n.read_at) readOne.mutate(n.id); if (to) navigate(to) }}
                      className="flex w-full gap-3 px-4 py-2.5 text-left transition-colors hover:bg-subtle">
                      <span className={cn('mt-0.5 grid size-7 shrink-0 place-items-center rounded-full', n.read_at ? 'bg-muted text-muted-foreground' : 'bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright')}>
                        <Icon className="size-3.5" aria-hidden />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className={cn('block text-sm', !n.read_at && 'font-medium')}>{n.title}</span>
                        {n.body && <span className="mt-0.5 line-clamp-2 block text-xs text-muted-foreground">{n.body}</span>}
                        <span className="mt-0.5 block text-xs text-muted-foreground">{ago(n.created_at)}</span>
                      </span>
                      {!n.read_at && <span aria-label="unread" className="mt-2 size-2 shrink-0 rounded-full bg-brand" />}
                    </Popover.Close>
                  </li>
                )
              })}
            </ul>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
