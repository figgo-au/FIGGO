import { useEffect, useState } from 'react'
import { ArrowUp, Check, Heart, Loader2, MapPin, MessageCircle, Send, Star, ThumbsUp } from 'lucide-react'
import { reducedMotion, useCycle, useInView } from '@/components/motion'
import { brand } from '@/config/brand'
import { cn } from '@/lib/utils'
import { PostArt, type Scene } from './PostArt'

// The three animated feature visuals on the landing page, plus the industry tabs.
// All drawn, all looping only while on screen.

const frame = 'relative overflow-hidden rounded-2xl border bg-card shadow-[0_24px_60px_-24px_oklch(0.2_0.05_264/0.25)]'

/* 1. Chat: the owner types a request, the agent plans the week. */
const ASK = 'Promote our long weekend hours and the new brunch menu'
const STEPS = ['Reading your business profile', 'Checking what is already scheduled', 'Planning 7 posts', 'Writing for Instagram, Facebook and Google']

export function ChatDemo() {
  const [ref, inView] = useInView<HTMLDivElement>()
  const [typed, setTyped] = useState(0)
  const [step, setStep] = useState(-1)

  useEffect(() => {
    if (!inView) return
    if (reducedMotion()) { setTyped(ASK.length); setStep(STEPS.length); return }
    let cancelled = false
    const timers: number[] = []
    const later = (fn: () => void, ms: number) => timers.push(window.setTimeout(() => !cancelled && fn(), ms))
    const run = () => {
      setTyped(0); setStep(-1)
      for (let c = 1; c <= ASK.length; c++) later(() => setTyped(c), 300 + c * 38)
      const t = 300 + ASK.length * 38 + 400
      STEPS.forEach((_, s) => later(() => setStep(s), t + s * 900))
      later(() => setStep(STEPS.length), t + STEPS.length * 900)
      later(run, t + STEPS.length * 900 + 3500)
    }
    run()
    return () => { cancelled = true; timers.forEach(clearTimeout) }
  }, [inView])

  return (
    <div ref={ref} className={cn(frame, 'flex min-h-[380px] flex-col p-5 sm:p-6')} role="img" aria-label="Asking for a campaign in plain words, and the week being planned">
      <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-brand px-4 py-2.5 text-sm text-brand-foreground">
        {ASK.slice(0, typed) || ' '}{typed < ASK.length && <span className="ml-0.5 inline-block h-4 w-px animate-pulse bg-current align-middle" />}
      </div>
      <div className="mt-5 space-y-2.5">
        {STEPS.map((s, n) => (
          <div key={s} className={cn('flex items-center gap-2.5 text-sm transition-all duration-500',
            step >= n ? 'translate-y-0 opacity-100' : 'translate-y-1 opacity-0')}>
            {step > n ? <Check className="size-4 text-st-published" /> : <Loader2 className="size-4 animate-spin text-muted-foreground" />}
            <span className={step > n ? 'text-muted-foreground' : ''}>{s}</span>
          </div>
        ))}
      </div>
      <div className={cn('mt-auto rounded-xl border bg-subtle p-3 transition-all duration-500',
        step >= STEPS.length ? 'translate-y-0 opacity-100' : 'translate-y-3 opacity-0')}>
        <div className="flex items-center gap-3">
          <div className="flex -space-x-3">
            {(['cafe', 'beauty', 'fitness'] as Scene[]).map(s => <PostArt key={s} scene={s} className="size-10 rounded-md ring-2 ring-subtle" />)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium">7 posts ready to review</p>
            <p className="text-xs text-muted-foreground">Long weekend + brunch · Thu to Wed</p>
          </div>
          <span className="rounded-md bg-primary px-2.5 py-1.5 text-xs font-medium text-primary-foreground">Review</span>
        </div>
      </div>
      <div className="mt-4 flex items-center gap-2 rounded-xl border px-3 py-2 text-sm text-muted-foreground">
        <span className="flex-1">Ask for anything…</span>
        <span className="grid size-7 place-items-center rounded-lg bg-primary text-primary-foreground"><ArrowUp className="size-4" /></span>
      </div>
    </div>
  )
}

/* 2. Platforms: the same post, written three ways, cards rotate to the front. */
const CAPTION = 'Brunch is back this Saturday from 8am. Walk-ins welcome, bookings for six or more.'
export function PlatformsDemo() {
  const [ref, front] = useCycle(3, 2600)
  const order = [0, 1, 2].map(k => (k - front + 3) % 3)   // 0 = front
  const pose = ['z-30 translate-x-0 rotate-0 scale-100', 'z-20 translate-x-[18%] rotate-6 scale-95 opacity-80', 'z-10 -translate-x-[18%] -rotate-6 scale-95 opacity-80']

  return (
    <div ref={ref} className={cn(frame, 'grid min-h-[380px] place-items-center bg-subtle p-6')} role="img" aria-label="One post written separately for Instagram, Facebook and Google">
      <div className="relative h-[330px] w-[230px]">
        {/* Instagram */}
        <div className={cn('absolute inset-0 rounded-[22px] border bg-card p-2.5 shadow-xl transition-all duration-700', pose[order[0]])}>
          <div className="flex items-center gap-2 px-1 pb-2"><span className="size-6 rounded-full bg-gradient-to-tr from-[oklch(0.75_0.18_60)] to-[oklch(0.6_0.22_350)]" /><span className="text-xs font-semibold">thebeanco</span></div>
          <PostArt scene="cafe" headline="Brunch is back" kicker="Saturdays" className="rounded-lg text-sm" />
          <div className="flex gap-3 px-1 pt-2 text-foreground"><Heart className="size-4" /><MessageCircle className="size-4" /><Send className="size-4" /></div>
          <p className="line-clamp-3 px-1 pt-1.5 text-[11px] leading-snug"><b>thebeanco</b> {CAPTION} <span className="text-brand">#newtown #brunch</span></p>
        </div>
        {/* Facebook */}
        <div className={cn('absolute inset-0 rounded-[22px] border bg-card p-3 shadow-xl transition-all duration-700', pose[order[1]])}>
          <div className="flex items-center gap-2"><span className="size-7 rounded-full bg-[oklch(0.55_0.18_260)]" /><div><p className="text-xs font-semibold">The Bean Co.</p><p className="text-[10px] text-muted-foreground">Just now · Public</p></div></div>
          <p className="mt-2 text-[11px] leading-snug">{CAPTION} Our new brunch menu has three vegetarian dishes and the return of the hash brown stack. See you there!</p>
          <PostArt scene="cafe" className="mt-2 rounded-md" />
          <div className="mt-2 flex justify-between border-t pt-1.5 text-[10px] text-muted-foreground"><span className="flex items-center gap-1"><ThumbsUp className="size-3" />Like</span><span>Comment</span><span>Share</span></div>
        </div>
        {/* Google Business Profile */}
        <div className={cn('absolute inset-0 rounded-[22px] border bg-card p-3 shadow-xl transition-all duration-700', pose[order[2]])}>
          <p className="text-sm font-semibold">The Bean Co.</p>
          <p className="flex items-center gap-1 text-[10px] text-muted-foreground"><span className="flex text-[oklch(0.78_0.16_80)]">{[0, 1, 2, 3, 4].map(s => <Star key={s} className="size-2.5 fill-current" />)}</span> Café · <MapPin className="size-2.5" /> King St, Newtown</p>
          <div className="mt-3 rounded-lg border p-2">
            <PostArt scene="cafe" className="rounded-md" />
            <p className="mt-2 text-[11px] leading-snug">Brunch returns Saturday from 8am. Walk-ins welcome; book for groups of six or more.</p>
            <span className="mt-2 inline-block rounded-full border px-2.5 py-1 text-[10px] font-medium text-brand">Learn more</span>
          </div>
        </div>
      </div>
      <div className="absolute bottom-4 left-0 right-0 flex justify-center gap-1.5" aria-hidden>
        {['Instagram', 'Facebook', 'Google'].map((p, k) => (
          <span key={p} className={cn('rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors', front === k ? 'bg-foreground text-background' : 'bg-card text-muted-foreground')}>{p}</span>
        ))}
      </div>
    </div>
  )
}

/* 3. Calendar: a post is dragged to another day; the week fills one post a day. */
const CAL: { d: number; scene: Scene; s: 'p' | 's' | 'a' }[] = [
  { d: 0, scene: 'cafe', s: 'p' }, { d: 1, scene: 'beauty', s: 'p' }, { d: 3, scene: 'fitness', s: 's' },
  { d: 4, scene: 'home', s: 'a' }, { d: 5, scene: 'trades', s: 'a' }, { d: 6, scene: 'cafe', s: 'a' },
]
export function CalendarDemo() {
  const [ref, i] = useCycle(2, 2200)
  const moved = i === 1
  return (
    <div ref={ref} className={cn(frame, 'min-h-[380px] p-5 sm:p-6')} role="img" aria-label="A calendar where a post is dragged from one day to another">
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold">October</p>
        <div className="flex gap-1.5 text-[11px]">
          <Legend c="bg-st-published" l="Published" /><Legend c="bg-st-scheduled" l="Scheduled" /><Legend c="bg-st-awaiting" l="To approve" />
        </div>
      </div>
      <div className="mt-4 grid grid-cols-7 gap-1.5 text-center text-[11px] text-muted-foreground">
        {['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((d, n) => <span key={n}>{d}</span>)}
      </div>
      <div className="relative mt-1.5 grid grid-cols-7 gap-1.5">
        {Array.from({ length: 14 }, (_, n) => (
          <div key={n} className={cn('aspect-[3/4] rounded-lg border bg-subtle p-1 text-left text-[10px] text-muted-foreground',
            n === 2 && moved && 'border-dashed border-brand bg-brand-soft')}>{12 + n}</div>
        ))}
        {CAL.map(p => (
          <Thumb key={p.d} col={p.d} row={0} scene={p.scene} s={p.s} />
        ))}
        {/* The one being dragged: from day 2 of week 2 to Wednesday of week 1. */}
        <Thumb col={moved ? 2 : 1} row={moved ? 0 : 1} scene="home" s="s" dragging={!moved} />
      </div>
      <p className="mt-5 flex items-center gap-2 rounded-lg bg-subtle px-3 py-2.5 text-xs text-muted-foreground">
        <Check className="size-3.5 text-st-published" />One post per platform per day, so {brand.name} never floods your followers.
      </p>
    </div>
  )
}

function Thumb({ col, row, scene, s, dragging }: { col: number; row: number; scene: Scene; s: 'p' | 's' | 'a'; dragging?: boolean }) {
  // Positioned over the grid by percentages so it can glide between cells.
  return (
    <div className={cn('absolute transition-all duration-700 ease-[cubic-bezier(0.2,0.8,0.2,1)]', dragging && 'z-10 -rotate-3 scale-110 shadow-xl')}
      style={{ left: `calc(${col} * (100% + 6px) / 7 + 4px)`, top: `calc(${row} * 50% + 18px)`, width: 'calc((100% - 36px) / 7 - 8px)' }}>
      <div className="relative">
        <PostArt scene={scene} className="rounded-md" />
        <span className={cn('absolute -right-1 -top-1 size-2.5 rounded-full ring-2 ring-card', { p: 'bg-st-published', s: 'bg-st-scheduled', a: 'bg-st-awaiting' }[s])} />
      </div>
    </div>
  )
}

const Legend = ({ c, l }: { c: string; l: string }) => (
  <span className="hidden items-center gap-1 text-muted-foreground sm:inline-flex"><span className={cn('size-1.5 rounded-full', c)} />{l}</span>
)

/* Industry tabs: what a post looks like for different kinds of business. */
const SAMPLES: { id: string; label: string; scene: Scene; name: string; kicker: string; headline: string; caption: string }[] = [
  { id: 're', label: 'Real estate', scene: 'home', name: 'Harbour & Co Property', kicker: 'Just listed', headline: '3 bed terrace, Balmain', caption: 'Just listed: a light-filled three-bedroom terrace a short stroll from Darling St. Open home Saturday 10 to 10:30. Guide on request.' },
  { id: 'cafe', label: 'Cafés', scene: 'cafe', name: 'The Bean Co.', kicker: 'This Saturday', headline: 'Brunch is back', caption: 'Brunch returns this Saturday from 8am. Walk-ins welcome; book ahead for groups of six or more. See you on King St.' },
  { id: 'trades', label: 'Trades', scene: 'trades', name: 'Northside Electrical', kicker: 'Before summer', headline: 'Get your aircon checked', caption: 'Summer is coming. Book a split-system service now and beat the first heatwave rush. Licensed, local, on time.' },
  { id: 'beauty', label: 'Beauty', scene: 'beauty', name: 'Glow Studio', kicker: 'New this month', headline: 'Lash lifts are here', caption: 'Now offering lash lifts and tints, done in under an hour. Book online or call the studio to find a time that suits.' },
  { id: 'fitness', label: 'Fitness', scene: 'fitness', name: 'Peak Strength Gym', kicker: 'Members', headline: '6am class is back', caption: 'Our 6am strength class returns Monday. Small groups, proper coaching, and you are at work by 7:30.' },
]

export function IndustryTabs() {
  const [tab, setTab] = useState(SAMPLES[1].id)
  const s = SAMPLES.find(x => x.id === tab)!
  return (
    <div>
      <div role="tablist" aria-label="Kind of business" className="flex flex-wrap gap-2">
        {SAMPLES.map(x => (
          <button key={x.id} role="tab" aria-selected={tab === x.id} aria-controls="industry-panel" onClick={() => setTab(x.id)}
            className={cn('rounded-full border px-4 py-2 text-sm font-medium transition-all',
              tab === x.id ? 'border-transparent bg-foreground text-background shadow-md' : 'bg-card text-muted-foreground hover:border-foreground/20 hover:text-foreground')}>
            {x.label}
          </button>
        ))}
      </div>
      <div id="industry-panel" role="tabpanel" key={s.id}
        className="mt-8 grid items-center gap-8 animate-in fade-in slide-in-from-bottom-3 duration-500 md:grid-cols-[minmax(0,340px)_1fr]">
        <div className={cn(frame, 'p-3')}>
          <div className="flex items-center gap-2 px-1 pb-2.5">
            <span className="size-7 rounded-full bg-brand-soft" /><span className="text-sm font-semibold">{s.name}</span>
          </div>
          <PostArt scene={s.scene} kicker={s.kicker} headline={s.headline} className="rounded-xl text-xl" />
        </div>
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Example caption</p>
          <p className="mt-3 text-pretty text-xl leading-relaxed tracking-[-0.01em] sm:text-2xl">“{s.caption}”</p>
          <ul className="mt-6 space-y-2 text-sm text-muted-foreground">
            {['Written in your voice, from your profile', 'No prices or offers you did not give us', 'Picture from your own photos when you have them'].map(t => (
              <li key={t} className="flex items-center gap-2"><Check className="size-4 text-brand" aria-hidden />{t}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  )
}
