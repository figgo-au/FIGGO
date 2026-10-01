import { Link } from 'react-router-dom'
import { ArrowRight, Check, ImageIcon, MessageSquareText, ShieldCheck } from 'lucide-react'
import { CountUp, Reveal } from '@/components/motion'
import { brand } from '@/config/brand'
import { ProductPreview } from './ProductPreview'
import { CalendarDemo, ChatDemo, IndustryTabs, PlatformsDemo } from './Showcase'

export function LandingPage() {
  return (
    <>
      <Hero />
      <Industries />
      <Showcase />
      <Examples />
      <Numbers />
      <Trust />
      <Faq />
      <FinalCta />
    </>
  )
}

/** Two slow-drifting colour blobs and a faint grid: the backdrop for dark sections. */
function NightBackdrop({ grid = true }: { grid?: boolean }) {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      {grid && <div className="absolute inset-0 [background-image:linear-gradient(var(--night-line)_1px,transparent_1px),linear-gradient(90deg,var(--night-line)_1px,transparent_1px)] [background-size:56px_56px] [mask-image:radial-gradient(ellipse_70%_55%_at_50%_0%,black,transparent)]" />}
      <div className="glow-blob absolute -top-48 left-[10%] h-[520px] w-[620px] rounded-full bg-brand-bright/30 blur-[130px]" />
      <div className="glow-blob absolute -top-24 right-[5%] h-[420px] w-[480px] rounded-full bg-pop/20 blur-[130px]" style={{ animationDelay: '-7s' }} />
    </div>
  )
}

function Hero() {
  return (
    <section className="relative overflow-hidden bg-night text-night-ink">
      <NightBackdrop />
      <div className="relative mx-auto max-w-6xl px-4 pt-16 pb-20 sm:px-6 sm:pt-24 md:pb-28">
        <div className="mx-auto max-w-3xl text-center">
          <p className="mb-6 inline-flex items-center gap-2 rounded-full border border-night-line bg-white/5 px-3 py-1 text-xs text-night-muted animate-in fade-in slide-in-from-top-2 duration-700">
            <span className="relative flex size-1.5"><span className="absolute inline-flex size-full animate-ping-soft rounded-full bg-brand-bright" /><span className="relative size-1.5 rounded-full bg-brand-bright" /></span>
            For small businesses in {brand.country}
          </p>
          <h1 className="text-balance text-4xl font-semibold tracking-[-0.035em] animate-in fade-in slide-in-from-bottom-4 duration-700 sm:text-6xl sm:leading-[1.05]">
            Your social media, planned, written and posted.{' '}
            <span className="bg-gradient-to-r from-brand-bright to-pop bg-clip-text text-transparent">Every week.</span>
          </h1>
          <p className="mx-auto mt-6 max-w-xl text-pretty text-base leading-relaxed text-night-muted animate-in fade-in slide-in-from-bottom-4 duration-700 [animation-delay:120ms] [animation-fill-mode:both] sm:text-lg">
            Tell {brand.name} what you want to promote. It plans the week, writes every post for
            Instagram, Facebook and Google, and publishes each one on time. Nothing goes out until you approve it.
          </p>
          <div className="mt-9 flex flex-col items-center justify-center gap-3 animate-in fade-in slide-in-from-bottom-4 duration-700 [animation-delay:240ms] [animation-fill-mode:both] sm:flex-row">
            <Link to="/signup" className="group inline-flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-brand px-5 text-sm font-medium text-brand-foreground shadow-[0_8px_30px_-6px_var(--brand)] transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_40px_-6px_var(--brand)] sm:w-auto">
              Get started <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
            <a href="#how-it-works" className="inline-flex h-11 w-full items-center justify-center rounded-lg border border-night-line bg-white/5 px-5 text-sm text-night-ink transition-colors hover:bg-white/10 sm:w-auto">
              See how it works
            </a>
          </div>
        </div>

        <div className="relative mx-auto mt-16 max-w-5xl animate-in fade-in slide-in-from-bottom-8 duration-1000 [animation-delay:350ms] [animation-fill-mode:both] sm:mt-20">
          <ProductPreview />
          <p className="mt-4 text-center text-xs text-night-muted">Illustration of a typical week for a local café.</p>
        </div>
      </div>
    </section>
  )
}

const INDUSTRIES = ['Real estate', 'Cafés', 'Restaurants', 'Trades', 'Beauty', 'Fitness', 'Retail', 'Professional services', 'Allied health', 'Hospitality']

function Industries() {
  // Rendered twice side by side and slid by half its width, so the loop is seamless.
  const row = (hidden: boolean) => INDUSTRIES.map(i => (
    <li key={i + hidden} aria-hidden={hidden || undefined} className="flex shrink-0 items-center gap-10 text-sm font-medium text-foreground/70">
      {i}<span aria-hidden className="size-1 rounded-full bg-border" />
    </li>
  ))
  return (
    <section className="border-b bg-background py-8" aria-label="Who it is for">
      <p className="mb-5 text-center text-xs font-medium uppercase tracking-wider text-muted-foreground">Written for the way local businesses talk</p>
      <div className="overflow-hidden [mask-image:linear-gradient(90deg,transparent,black_12%,black_88%,transparent)]">
        <ul className="flex w-max animate-marquee gap-10 pr-10 hover:[animation-play-state:paused]">
          {row(false)}{row(true)}
        </ul>
      </div>
    </section>
  )
}

function SectionHead({ eyebrow, title, body, center }: { eyebrow: string; title: string; body?: string; center?: boolean }) {
  return (
    <Reveal className={center ? 'mx-auto max-w-2xl text-center' : 'max-w-2xl'}>
      <p className="text-sm font-semibold text-brand">{eyebrow}</p>
      <h2 className="mt-3 text-balance text-3xl font-semibold tracking-[-0.025em] sm:text-4xl">{title}</h2>
      {body && <p className="mt-4 text-pretty text-base leading-relaxed text-muted-foreground">{body}</p>}
    </Reveal>
  )
}

const ROWS = [
  {
    n: '01', title: 'Ask in your own words',
    body: 'Type what you want to promote, like you would tell a staff member. It reads your business profile, checks what is already booked in, and plans a week that builds rather than seven unrelated posts.',
    points: ['Open days, launches, seasonal offers, new listings', 'Uses your suburb, services and tone of voice'],
    visual: <ChatDemo />,
  },
  {
    n: '02', title: 'Every platform, written for it',
    body: 'One idea becomes an Instagram caption with hashtags, a fuller Facebook post and a short Google Business Profile update. Each one reads like it belongs where it is posted.',
    points: ['Instagram, Facebook and Google Business Profile', 'A picture for every post, from your own photos first'],
    visual: <PlatformsDemo />,
  },
  {
    n: '03', title: 'You approve, it publishes on time',
    body: 'Read each post, change anything, and approve with a tap, one at a time or a whole week. Drag a post to another day. Every approved post goes out at its time, and nothing goes out without your yes.',
    points: ['One post per platform per day, never a flood', 'Missed one? It simply does not go out'],
    visual: <CalendarDemo />,
  },
]

function Showcase() {
  return (
    <section id="how-it-works" className="scroll-mt-16 bg-background">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28">
        <SectionHead center eyebrow="How it works" title="From one sentence to a week of posts" body="Three steps, and the middle one is ours." />
        <div className="mt-16 space-y-20 sm:mt-20 sm:space-y-28">
          {ROWS.map((r, k) => (
            <div key={r.n} className="grid items-center gap-10 md:grid-cols-2 md:gap-16">
              <Reveal className={k % 2 ? 'md:order-2' : ''}>
                <span className="inline-flex items-center gap-2 rounded-full bg-brand-soft px-3 py-1 font-mono text-xs font-medium text-brand">Step {r.n}</span>
                <h3 className="mt-5 text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">{r.title}</h3>
                <p className="mt-4 text-pretty leading-relaxed text-muted-foreground">{r.body}</p>
                <ul className="mt-6 space-y-2.5 text-sm">
                  {r.points.map(p => (
                    <li key={p} className="flex items-start gap-2.5"><span className="mt-0.5 grid size-4 shrink-0 place-items-center rounded-full bg-brand text-brand-foreground"><Check className="size-2.5" strokeWidth={3} /></span>{p}</li>
                  ))}
                </ul>
              </Reveal>
              <Reveal delay={120} className={k % 2 ? 'md:order-1' : ''}>{r.visual}</Reveal>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

function Examples() {
  return (
    <section id="features" className="relative scroll-mt-16 overflow-hidden border-t bg-subtle">
      <div aria-hidden className="pointer-events-none absolute -right-40 top-20 size-[500px] rounded-full bg-brand/10 blur-[120px]" />
      <div className="relative mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28">
        <SectionHead eyebrow="See what it writes" title="Sounds like your business, not like a robot" body="Pick a kind of business to see the sort of post it writes. These are examples, written for made-up businesses." />
        <Reveal className="mt-10"><IndustryTabs /></Reveal>
      </div>
    </section>
  )
}

// Every number here is either something the product does (checkable in the app) or an
// estimate that says it is one and shows its working. No invented customer results.
function Numbers() {
  const items = [
    { node: <CountUp whenSeen value={14} />, label: 'posts written for your first two weeks', note: 'Ready the day you sign up.' },
    { node: <CountUp whenSeen value={3} />, label: 'platforms from one approval', note: 'Instagram, Facebook and Google Business Profile.' },
    { node: <><CountUp whenSeen value={1} /> tap</>, label: 'to approve a post', note: 'Or a whole week at once.' },
    { node: <CountUp whenSeen prefix="~" value={15} suffix=" hrs" />, label: 'a month back', note: 'Our estimate*' },
  ]
  return (
    <section className="relative overflow-hidden bg-night text-night-ink">
      <NightBackdrop grid={false} />
      <div className="relative mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-24">
        <div className="grid gap-px overflow-hidden rounded-2xl border border-night-line bg-night-line sm:grid-cols-2 lg:grid-cols-4">
          {items.map((n, k) => (
            <Reveal key={n.label} delay={k * 90} className="bg-night/85 p-6 backdrop-blur sm:p-8">
              <p className="text-5xl font-semibold tracking-[-0.04em]">{n.node}</p>
              <p className="mt-3 text-sm font-medium">{n.label}</p>
              <p className="mt-1 text-sm text-night-muted">{n.note}</p>
            </Reveal>
          ))}
        </div>
        <p className="mt-4 text-xs leading-relaxed text-night-muted">
          * Our estimate, not a measured result. It assumes one post a day and about 30 minutes to plan,
          write, find a picture for and schedule each post by hand. Your time saved will depend on how you post today.
        </p>
      </div>
    </section>
  )
}

const TRUST = [
  { icon: ShieldCheck, title: 'Never makes up a price', body: 'It will not invent a price, discount or figure you did not give it. Inventing one can breach Australian Consumer Law, so every post is checked before it is saved.' },
  { icon: ImageIcon, title: 'Your photos first', body: 'Your own photos and logo are used first. Where there is no suitable photo it designs a graphic, and any AI illustration is labelled as one.' },
  { icon: MessageSquareText, title: 'Change anything by asking', body: '"Make Thursday shorter." "Mention the long weekend." Edits are a sentence, not a form.' },
]

function Trust() {
  return (
    <section className="bg-background">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28">
        <SectionHead eyebrow="Built to be trusted" title="Honest marketing, with you in charge" />
        <div className="mt-12 grid gap-5 md:grid-cols-3">
          {TRUST.map((f, k) => (
            <Reveal key={f.title} delay={k * 100}
              className="group rounded-2xl border bg-card p-6 transition-all duration-300 hover:-translate-y-1 hover:border-brand/30 hover:shadow-[0_20px_50px_-20px_oklch(0.3_0.1_264/0.3)] sm:p-7">
              <span className="inline-flex size-10 items-center justify-center rounded-xl bg-brand-soft text-brand transition-transform duration-300 group-hover:-rotate-6 group-hover:scale-110">
                <f.icon className="size-5" aria-hidden />
              </span>
              <h3 className="mt-5 font-semibold tracking-tight">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{f.body}</p>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  )
}

const FAQS = [
  { q: 'Does anything get posted without me seeing it?', a: 'No. Every post waits for your approval. If you do not approve a post before its time, it simply does not go out.' },
  { q: 'Which platforms does it post to?', a: 'Instagram, Facebook and your Google Business Profile. You choose which platforms each post goes to.' },
  { q: 'Will it sound like me?', a: 'You describe how you like to sound when you sign up, and list anything to avoid. You can edit any post before approving it.' },
  { q: 'What if I do not have good photos?', a: 'Upload what you have and those are used first. Otherwise it designs a clean graphic with your headline. Any AI-made illustration is labelled as one.' },
  { q: 'Can I change a post after approving it?', a: 'Yes, up until it is published. You can edit the words, move it to another day, or take it back to draft.' },
]

function Faq() {
  return (
    <section id="faq" className="scroll-mt-16 border-t bg-subtle">
      <div className="mx-auto grid max-w-6xl gap-12 px-4 py-20 sm:px-6 sm:py-28 lg:grid-cols-[1fr_1.4fr]">
        <SectionHead eyebrow="FAQ" title="Questions owners ask us" body={`Something else? Email ${brand.contactEmail}.`} />
        <Reveal delay={100} className="divide-y rounded-2xl border bg-card">
          {FAQS.map(f => (
            <details key={f.q} className="group px-5 py-1 sm:px-6">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-left font-medium transition-colors hover:text-brand [&::-webkit-details-marker]:hidden">
                {f.q}
                <span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full bg-muted text-muted-foreground transition-all duration-300 group-open:rotate-45 group-open:bg-brand group-open:text-brand-foreground">+</span>
              </summary>
              <p className="pb-5 text-sm leading-relaxed text-muted-foreground animate-in fade-in slide-in-from-top-1 duration-300">{f.a}</p>
            </details>
          ))}
        </Reveal>
      </div>
    </section>
  )
}

function FinalCta() {
  return (
    <section className="bg-background px-4 pb-20 sm:px-6 sm:pb-28">
      <Reveal className="relative mx-auto max-w-6xl overflow-hidden rounded-3xl bg-night px-6 py-16 text-night-ink sm:px-12 sm:py-20">
        <NightBackdrop grid={false} />
        <div className="relative flex flex-col items-start gap-8 md:flex-row md:items-center md:justify-between">
          <div>
            <h2 className="max-w-xl text-balance text-3xl font-semibold tracking-[-0.025em] sm:text-4xl">Get your first two weeks written today.</h2>
            <ul className="mt-5 flex flex-col gap-2 text-sm text-night-muted sm:flex-row sm:gap-6">
              {['Set up in about two minutes', 'Approve before anything posts', 'Edit anything before it posts'].map(t => (
                <li key={t} className="flex items-center gap-2"><Check className="size-4 text-brand-bright" aria-hidden />{t}</li>
              ))}
            </ul>
          </div>
          <Link to="/signup" className="group inline-flex h-12 shrink-0 items-center gap-2 rounded-lg bg-night-ink px-6 text-sm font-semibold text-night transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_40px_-8px_oklch(1_0_0/0.4)]">
            Get started <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
          </Link>
        </div>
      </Reveal>
    </section>
  )
}
