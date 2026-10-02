import { BellRing, CalendarDays, Check, CheckCircle2, LayoutDashboard, MessageSquare, Settings, Sparkles } from 'lucide-react'
import { useCycle } from '@/components/motion'
import { cn } from '@/lib/utils'
import { PostArt, type Scene } from './PostArt'

// The hero's live demo: a drawn app window that approves a week of posts on its own,
// one at a time: highlight a day, press Approve, the post flips to Scheduled, move on.
// Drawn rather than a video or screenshot, so it is sharp at any width, follows the
// palette, costs a few KB, and never shows a real customer's data.

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const POSTS: { day: number; time: string; scene: Scene; headline: string; caption: string }[] = [
  { day: 3, time: '7:30 am', scene: 'cafe', headline: 'Open all long weekend', caption: "Coffee's on all long weekend, Saturday to Monday, 7am till 2pm. Same beans, same faces, and the banana bread is back." },
  { day: 4, time: '8:00 am', scene: 'cafe', headline: 'Meet Sam, our head barista', caption: 'Sam has pulled more shots on King St than anyone alive. Say hi on Friday and ask about the new single origin.' },
  { day: 5, time: '9:00 am', scene: 'cafe', headline: 'Brunch is back on Saturdays', caption: 'Brunch menu returns this Saturday from 8am. Bookings for groups of six or more, walk-ins for everyone else.' },
  { day: 6, time: '10:00 am', scene: 'cafe', headline: 'Thanks for a big week', caption: 'Thank you for a huge week, Newtown. We are closed Monday for a rest and back Tuesday at 7.' },
]

export function ProductPreview() {
  // 4 posts x 3 phases (waiting, pressing approve, approved).
  const [ref, i] = useCycle(POSTS.length * 3, 1500)
  const current = Math.floor(i / 3)
  const phase = i % 3
  const post = POSTS[current]
  const approved = phase === 2

  const dayState = (d: number) => {
    if (d < 2) return 'published'
    if (d === 2) return 'scheduled'
    const k = POSTS.findIndex(p => p.day === d)
    if (k < current || (k === current && approved)) return 'scheduled'
    return 'awaiting'
  }
  const toApprove = POSTS.length - current - (approved ? 1 : 0)

  return (
    <div ref={ref} className="relative">
      {/* Floating cards: desktop only, decoration around the window. */}
      <div aria-hidden className="absolute -left-20 bottom-20 z-10 hidden animate-float-slow xl:block">
        <FloatCard icon={<Sparkles className="size-4 text-brand-bright" />} title="14 posts written" body="Your first two weeks, ready" />
      </div>
      <div aria-hidden className="absolute -right-12 top-10 z-10 hidden animate-float xl:block" style={{ animationDelay: '-2s' }}>
        <FloatCard icon={<CheckCircle2 className="size-4 text-[oklch(0.78_0.14_155)]" />} title="Published to Instagram" body="Just now · Tuesday's post" live />
      </div>
      <div aria-hidden className="absolute -right-6 bottom-16 z-10 hidden animate-float-slow xl:block" style={{ animationDelay: '-4s' }}>
        <FloatCard icon={<BellRing className="size-4 text-pop" />} title="3 posts to approve" body="Tap to review" />
      </div>

      <div role="img" aria-label="The app approving a week of posts one by one"
        className="relative overflow-hidden rounded-xl border border-night-line bg-night-raised shadow-[0_40px_120px_-30px_oklch(0_0_0/0.7)] ring-1 ring-white/5">
        <div className="flex h-9 items-center gap-1.5 border-b border-night-line px-4" aria-hidden>
          <span className="size-2.5 rounded-full bg-[oklch(0.68_0.18_25)]/70" /><span className="size-2.5 rounded-full bg-[oklch(0.82_0.15_85)]/70" /><span className="size-2.5 rounded-full bg-[oklch(0.75_0.15_150)]/70" />
        </div>
        <div className="flex text-left" aria-hidden>
          <div className="hidden w-48 shrink-0 flex-col gap-1 border-r border-night-line p-3 text-[13px] text-night-muted md:flex">
            {([[LayoutDashboard, 'Home', true], [CalendarDays, 'Calendar'], [MessageSquare, 'New campaign'], [Settings, 'Business']] as const).map(([Icon, l, on]) => (
              <span key={l} className={cn('flex items-center gap-2 rounded-md px-2 py-1.5', on && 'bg-white/8 text-night-ink')}>
                <Icon className="size-4" />{l}
              </span>
            ))}
          </div>

          <div className="relative min-w-0 flex-1 p-4 sm:p-6">
            <div className="flex items-baseline justify-between gap-4">
              <div>
                <p className="text-[11px] uppercase tracking-wider text-night-muted">This week</p>
                <p className="mt-1 font-medium text-night-ink">Long weekend at the Bean Co.</p>
              </div>
              <span className="hidden items-center gap-1.5 rounded-full bg-pop/15 px-2.5 py-1 text-[11px] font-medium text-pop sm:inline-flex">
                <span className="relative flex size-1.5"><span className="absolute inline-flex size-full animate-ping-soft rounded-full bg-pop" /><span className="relative size-1.5 rounded-full bg-pop" /></span>
                {toApprove} to approve
              </span>
            </div>

            <div className="mt-5 grid grid-cols-7 gap-1.5">
              {DAYS.map((d, n) => {
                const st = dayState(n)
                return (
                  <div key={d} className={cn('rounded-lg border px-1 py-2 text-center transition-all duration-500',
                    n === post.day ? 'scale-105 border-brand-bright/70 bg-brand-bright/10' : 'border-night-line')}>
                    <p className="text-[10px] text-night-muted">{d}</p>
                    <p className="text-sm font-medium tabular-nums text-night-ink">{13 + n}</p>
                    <span className={cn('mx-auto mt-1.5 block size-1.5 rounded-full transition-colors duration-500', {
                      published: 'bg-[oklch(0.75_0.14_155)]', scheduled: 'bg-[oklch(0.72_0.13_255)]', awaiting: 'bg-[oklch(0.82_0.14_80)]',
                    }[st])} />
                  </div>
                )
              })}
            </div>

            <div key={current} className="mt-5 grid gap-4 rounded-lg border border-night-line bg-night p-3 animate-in fade-in slide-in-from-right-4 duration-500 sm:grid-cols-[180px_1fr] sm:p-4">
              <PostArt scene={post.scene} headline={post.headline} className="rounded-md text-base" />
              <div className="flex min-w-0 flex-col">
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span className={cn('rounded px-1.5 py-0.5 font-medium transition-colors duration-300',
                    approved ? 'bg-[oklch(0.72_0.13_255/0.18)] text-[oklch(0.80_0.10_255)]' : 'bg-[oklch(0.82_0.14_80/0.15)] text-[oklch(0.86_0.11_80)]')}>
                    {approved ? 'Scheduled' : 'Awaiting approval'}
                  </span>
                  <span className="text-night-muted">{DAYS[post.day]} {13 + post.day} · {post.time}</span>
                </div>
                <p className="mt-3 text-sm leading-relaxed text-night-ink/90">{post.caption}</p>
                <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-night-muted">
                  {['Instagram', 'Facebook', 'Google'].map(p => <span key={p} className="rounded border border-night-line px-1.5 py-0.5">{p}</span>)}
                </div>
                <div className="mt-auto flex gap-2 pt-4">
                  <span className={cn('inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-all duration-300',
                    approved ? 'bg-[oklch(0.75_0.14_155)] text-night' : 'bg-brand text-brand-foreground',
                    phase === 1 && 'scale-95 ring-4 ring-brand-bright/40')}>
                    <Check className="size-3.5" />{approved ? 'Approved' : 'Approve'}
                  </span>
                  <span className="rounded-md border border-night-line px-3 py-1.5 text-xs text-night-ink">Edit</span>
                </div>
              </div>
            </div>

            {/* The toast that confirms each approval. */}
            <div className={cn('pointer-events-none absolute bottom-4 right-4 flex items-center gap-2 rounded-lg border border-night-line bg-night-ink px-3 py-2 text-xs font-medium text-night shadow-xl transition-all duration-300',
              approved ? 'translate-y-0 opacity-100' : 'translate-y-2 opacity-0')}>
              <CheckCircle2 className="size-4 text-[oklch(0.55_0.14_155)]" /> Scheduled for {DAYS[post.day]} {post.time}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function FloatCard({ icon, title, body, live }: { icon: React.ReactNode; title: string; body: string; live?: boolean }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-night-raised/90 px-4 py-3 text-left shadow-2xl backdrop-blur">
      <span className="relative grid size-8 place-items-center rounded-lg bg-white/8">
        {icon}
        {live && <span className="absolute -right-0.5 -top-0.5 size-2 rounded-full bg-[oklch(0.78_0.14_155)] ring-2 ring-night-raised" />}
      </span>
      <div>
        <p className="text-sm font-medium text-night-ink">{title}</p>
        <p className="text-xs text-night-muted">{body}</p>
      </div>
    </div>
  )
}
