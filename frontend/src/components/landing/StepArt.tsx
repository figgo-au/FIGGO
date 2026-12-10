import type { ReactNode } from 'react'
import { Check, Heart, Leaf, MessageCircle, Send, Sprout } from 'lucide-react'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { Pill } from '@/components/ui/pill'
import { cn } from '@/lib/utils'

// The pictures beside "How it works", one per step, after the old branch's landing page
// (v1/frontend/src/pages/marketing/Showcase.tsx: a picture of the product beside each step).
// Drawn in code, not screenshots, so they never go stale or show a real customer. Each is a
// made-up business (Saltbush & Co., a plant nursery, as in the design lab) and says so
// under the picture. No numbers in them: no prices, counts or results we can't stand behind.

const BUSINESS = 'Saltbush & Co.'
const HANDLE = 'saltbush.co'

function Frame({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <figure>
      <div role="img" aria-label={label} className={cn('relative overflow-hidden rounded-xl border bg-card p-5 shadow-soft sm:p-6', className)}>
        {children}
      </div>
      <figcaption className="mt-3 text-center text-xs text-muted-foreground">Illustration · a made-up business</figcaption>
    </figure>
  )
}

// A picture standing in for a post's photo: the brand's greens with a sprig on top.
function PlantPicture({ className, caption }: { className?: string; caption?: string }) {
  return (
    <div className={cn('relative grid place-items-center overflow-hidden rounded-lg bg-linear-135 from-leaf-soft via-leaf/60 to-primary', className)}>
      <Sprout className="size-14 text-card/90" strokeWidth={1.5} aria-hidden="true" />
      {caption && <span className="absolute inset-x-3 bottom-3 rounded-md bg-card/90 px-2.5 py-1.5 text-xs font-semibold text-foreground">{caption}</span>}
    </div>
  )
}

/* 1. Tell FIGGO about your business: the profile it works from. */
export function ProfileArt() {
  const rows: [string, string][] = [
    ['What you sell', 'Native plants and garden design'],
    ['Who you sell to', 'Home gardeners around Fremantle'],
  ]
  return (
    <Frame label="A business profile: what the business sells, who it sells to, how it sounds, and two of its listings">
      <div className="flex items-center gap-3">
        <span className="grid size-10 place-items-center rounded-full bg-primary text-primary-foreground"><Leaf className="size-5" aria-hidden="true" /></span>
        <div>
          <p className="font-semibold">{BUSINESS}</p>
          <p className="text-xs text-muted-foreground">Plant nursery · Fremantle WA</p>
        </div>
      </div>
      <dl className="mt-5 space-y-3 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="rounded-lg border bg-background px-3 py-2.5">
            <dt className="text-xs text-muted-foreground">{k}</dt>
            <dd className="mt-0.5 font-medium">{v}</dd>
          </div>
        ))}
        <div className="rounded-lg border bg-background px-3 py-2.5">
          <dt className="text-xs text-muted-foreground">How you sound</dt>
          <dd className="mt-1.5 flex flex-wrap gap-1.5">
            {['Warm', 'Plain-spoken', 'A little cheeky'].map(t => <Pill key={t} tone="good">{t}</Pill>)}
          </dd>
        </div>
      </dl>
      <p className="mt-5 text-xs font-semibold tracking-wide text-muted-foreground uppercase">Listings</p>
      <ul className="mt-2 divide-y rounded-lg border text-sm">
        {['Kangaroo paw, Bush Pearl', 'Garden design visit'].map(t => (
          <li key={t} className="flex items-center gap-3 px-3 py-2.5">
            <PlantPicture className="size-8 rounded-md [&_svg]:size-4" />
            <span className="min-w-0 flex-1 truncate">{t}</span>
            <Check className="size-4 text-leaf-ink" aria-hidden="true" />
          </li>
        ))}
      </ul>
    </Frame>
  )
}

/* 2. FIGGO drafts the work: one post, written for Instagram, with Facebook's behind it. */
export function DraftArt() {
  const caption = 'Bush Pearl is flowering. Compact, pink and loved by honeyeaters: a kangaroo paw that stays happy in a pot.'
  return (
    <Frame label="A drafted post for a listing, written for Instagram, with the Facebook version behind it" className="grid place-items-center bg-background py-8">
      <div className="relative w-full max-w-72">
        {/* Facebook's version, tilted behind. */}
        <div aria-hidden="true" className="absolute inset-0 translate-x-[14%] rotate-6 rounded-xl border bg-card p-3 opacity-80 shadow-soft">
          <div className="flex items-center gap-2"><PlatformIcon platform="facebook" className="size-6" /><span className="text-xs font-semibold">{BUSINESS}</span></div>
          <p className="mt-2 line-clamp-3 text-[11px] leading-snug text-muted-foreground">{caption}</p>
        </div>
        <div className="relative rounded-xl border bg-card p-3 shadow-lift">
          <div className="flex items-center gap-2 pb-2.5">
            <PlatformIcon platform="instagram" className="size-6" />
            <span className="text-xs font-semibold">{HANDLE}</span>
            <Pill tone="attention" className="ml-auto">Draft</Pill>
          </div>
          <PlantPicture className="aspect-4/5" caption="Bush Pearl is flowering" />
          <div className="flex gap-3 pt-2.5 text-foreground" aria-hidden="true"><Heart className="size-4" /><MessageCircle className="size-4" /><Send className="size-4" /></div>
          <p className="line-clamp-3 pt-1.5 text-xs leading-snug"><b>{HANDLE}</b> {caption}</p>
        </div>
      </div>
    </Frame>
  )
}

/* 3. You approve, FIGGO does the rest: posts waiting, approved and published. */
export function ApproveArt() {
  const posts = [
    { title: 'Kangaroo paw, Bush Pearl', where: 'Instagram and Facebook', state: 'waiting' },
    { title: 'Garden design visit', where: 'Instagram', state: 'approved' },
    { title: 'Watering in the heat', where: 'Facebook', state: 'published' },
  ] as const
  return (
    <Frame label="A list of posts: one waiting for approval with an Approve button, one approved, one published">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <p className="font-semibold">Your posts</p>
        <p className="text-xs text-muted-foreground">Nothing goes out without you</p>
      </div>
      <ul className="mt-4 divide-y rounded-lg border">
        {posts.map(p => (
          <li key={p.title} className={cn('flex items-center gap-3 px-3 py-3', p.state === 'waiting' && 'bg-fig-soft/40')}>
            <PlantPicture className="size-10 shrink-0 rounded-md [&_svg]:size-5" />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{p.title}</p>
              <p className="truncate text-xs text-muted-foreground">{p.where}</p>
            </div>
            {p.state === 'waiting' && (
              <span className="inline-flex h-8 items-center gap-1.5 rounded-md bg-primary px-3 text-xs font-medium text-primary-foreground">
                <Check className="size-3.5" aria-hidden="true" />Approve
              </span>
            )}
            {p.state === 'approved' && <Pill tone="neutral">Approved</Pill>}
            {p.state === 'published' && <Pill tone="good"><Check aria-hidden="true" />Published</Pill>}
          </li>
        ))}
      </ul>
      <div className="mt-4 rounded-lg border border-dashed px-3 py-2.5 text-xs text-muted-foreground">
        Read it, edit the words if you like, then approve. You decide what goes out.
      </div>
    </Frame>
  )
}
