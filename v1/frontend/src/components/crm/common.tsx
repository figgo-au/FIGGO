import { Fragment, useState, type ReactNode } from 'react'
import { Check, CircleDot, Copy, Globe, Link2, MessagesSquare, Phone, Send, Sparkles, Tag, UserPlus, type LucideIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { CLASS_LABEL, initials, STAGE_LABEL } from '@/lib/crm/format'
import type { Classification, Stage } from '@/lib/crm/types'
import { FacebookIcon, InstagramIcon, WhatsAppIcon } from './BrandIcons'
import { cn } from '@/lib/utils'

// Small pieces every CRM screen shares, so a stage looks the same on the contact list, the
// contact page and the inbox.

const STAGE_STYLE: Record<Stage, string> = {
  new: 'bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright',
  contacted: 'bg-st-scheduled-soft text-st-scheduled',
  qualified: 'bg-pop-soft text-pop-ink',
  booked: 'bg-st-published-soft text-st-published',
  won: 'bg-st-published text-white',
  lost: 'bg-st-expired-soft text-st-expired',
}

export function StageBadge({ stage, className }: { stage: Stage; className?: string }) {
  return <span className={cn('inline-flex h-5 items-center rounded-full px-2 text-xs font-medium whitespace-nowrap', STAGE_STYLE[stage], className)}>{STAGE_LABEL[stage]}</span>
}

const CLASS_STYLE: Record<Classification, string> = {
  highly_probable: 'text-st-published', needs_follow_up: 'text-st-awaiting', rejected: 'text-st-expired', unclassified: 'text-muted-foreground',
}

/** The AI's verdict on a lead. Icon + words, never colour alone. */
export function ClassificationBadge({ value, className }: { value: Classification; className?: string }) {
  if (value === 'unclassified') return null
  return (
    <span className={cn('inline-flex items-center gap-1 text-xs font-medium whitespace-nowrap', CLASS_STYLE[value], className)}>
      <CircleDot className="size-3" aria-hidden />{CLASS_LABEL[value]}
    </span>
  )
}

type IconLike = LucideIcon | typeof InstagramIcon
const SOURCE: Record<string, [string, IconLike]> = {
  instagram_dm: ['Instagram', InstagramIcon], facebook_dm: ['Facebook', FacebookIcon], whatsapp: ['WhatsApp', WhatsAppIcon],
  web_chat: ['Web chat', MessagesSquare], voice_call: ['Phone call', Phone], reel_popup: ['Reel enquiry', Sparkles],
  link_hub: ['Link in bio', Link2], manual: ['Added by you', UserPlus], import: ['Import', UserPlus],
  referral: ['Referral', Send], flash_offer: ['Flash offer', Tag],
}

export function SourceTag({ source, className }: { source: string; className?: string }) {
  const [label, Icon] = SOURCE[source] ?? [source, Globe]
  return <span className={cn('inline-flex items-center gap-1.5 text-xs text-muted-foreground whitespace-nowrap', className)}><Icon className="size-3.5" aria-hidden />{label}</span>
}

const AVATAR_TINTS = ['from-brand to-brand-bright', 'from-pop to-st-awaiting', 'from-st-published to-brand-bright', 'from-st-scheduled to-brand']
export function ContactAvatar({ name, id, className }: { name: string | null; id: string; className?: string }) {
  const tint = AVATAR_TINTS[[...id].reduce((n, ch) => n + ch.charCodeAt(0), 0) % AVATAR_TINTS.length]
  return (
    <span aria-hidden className={cn('grid size-9 shrink-0 place-items-center rounded-full bg-gradient-to-br text-xs font-semibold text-white', tint, className)}>
      {initials(name)}
    </span>
  )
}

export function PageHeader({ eyebrow, title, description, actions }: { eyebrow: string; title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <p className="text-sm text-muted-foreground">{eyebrow}</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">{title}</h1>
        {description && <p className="mt-1.5 max-w-2xl text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

export function EmptyState({ icon: Icon, title, children, action, className }: { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={cn('flex flex-col items-center rounded-xl border border-dashed bg-card px-6 py-12 text-center', className)}>
      <span className="grid size-11 place-items-center rounded-full bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright"><Icon className="size-5" aria-hidden /></span>
      <p className="mt-4 font-medium">{title}</p>
      {children && <div className="mt-1.5 max-w-md text-sm text-muted-foreground">{children}</div>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

/** Segmented filter chips with counts, the same look as the Posts page filters. */
export function Chips<T extends string>({ items, value, onChange, counts, label }: {
  items: [T, string][]; value: T; onChange: (v: T) => void; counts?: Partial<Record<T, number>>; label: string
}) {
  return (
    <div role="group" aria-label={label} className="flex gap-2 overflow-x-auto pb-1">
      {items.map(([v, l]) => (
        <button key={v} aria-pressed={value === v} onClick={() => onChange(v)}
          className={cn('inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm transition-all',
            value === v ? 'border-transparent bg-foreground text-background' : 'bg-card text-muted-foreground hover:text-foreground')}>
          {l}{counts?.[v] !== undefined && <span className={cn('text-xs tabular-nums', value === v ? 'opacity-70' : 'text-muted-foreground/70')}>{counts[v]}</span>}
        </button>
      ))}
    </div>
  )
}

export function Section({ title, description, action, children, className }: { title: string; description?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn('rounded-xl border bg-card', className)}>
      <div className="flex items-start justify-between gap-3 border-b px-4 py-3 sm:px-5">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold">{title}</h2>
          {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
        </div>
        {action}
      </div>
      <div className="p-4 sm:p-5">{children}</div>
    </section>
  )
}

const CHANNEL: Record<string, [string, IconLike, string]> = {
  instagram_dm: ['Instagram', InstagramIcon, 'text-[#C13584] dark:text-[#E1306C]'],
  facebook_dm: ['Facebook', FacebookIcon, 'text-[#1877F2]'],
  whatsapp: ['WhatsApp', WhatsAppIcon, 'text-[#128C7E] dark:text-[#25D366]'],
  web_chat: ['Web chat', MessagesSquare, 'text-brand dark:text-brand-bright'],
  voice: ['Phone', Phone, 'text-st-scheduled'],
}

/** Where a conversation is happening. Brand colour on the icon only; the word carries meaning. */
export function ChannelBadge({ channel, className }: { channel: string; className?: string }) {
  const [label, Icon, tint] = CHANNEL[channel] ?? [channel, Globe, 'text-muted-foreground']
  return (
    <span className={cn('inline-flex items-center gap-1 text-[11px] text-muted-foreground', className)}>
      <Icon className={cn('size-3', tint)} aria-hidden />{label}
    </span>
  )
}

/** A web address that wraps after its slashes and dots, never in the middle of a word. A
 *  single part too long for the line still breaks, as a last resort. */
export function UrlText({ url, className }: { url: string; className?: string }) {
  const parts = url.split(/(?<=[/.?&=])/)
  return (
    <span className={cn('[overflow-wrap:anywhere]', className)}>
      {parts.map((p, i) => <Fragment key={i}>{p}<wbr /></Fragment>)}
    </span>
  )
}

/** Copies `text`, says "Copied" for a moment, and explains if the browser refused. */
export function CopyButton({ text, label = 'Copy', what = 'it', className }: { text: string; label?: string; what?: string; className?: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1500) }
    catch { toast.error(`Couldn’t copy. Select ${what} instead.`) }
  }
  return (
    <Button size="sm" variant="outline" className={className} onClick={copy}>
      {copied ? <Check /> : <Copy />}{copied ? 'Copied' : label}
    </Button>
  )
}
