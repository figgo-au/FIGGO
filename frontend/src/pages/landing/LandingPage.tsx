import { Link } from 'react-router-dom'
import {
  ArrowRight, BadgeCheck, ChartColumn, ChevronDown, Leaf, MessageCircle, Package, PenLine, Phone,
  ShieldCheck, Users, type LucideIcon,
} from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { DemoVideo } from '@/components/landing/DemoVideo'
import { LandingHeader } from '@/components/landing/LandingHeader'
import { Reveal } from '@/components/landing/Reveal'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { brand } from '@/config/brand'
import { getStartedTo } from '@/lib/getStarted'
import { useMe } from '@/lib/useMe'
import {
  BUSINESS_TYPES, CLOSING, FAQ, FEATURES, HERO, STATUS_LABEL, STEPS, TRUST, type FeatureStatus,
} from '@/content/landing'

// The landing page at "/", in Sadaf's theme (index.css; rules in DESIGN.md). The words are in
// content/landing.ts; this file only lays them out. Its structure follows the old branch's
// landing page: hero (with the demo video), who it's for, how it works, features, trust, FAQ,
// a closing call.

const FEATURE_ICON: Record<string, LucideIcon> = {
  posts: PenLine, listings: Package, insights: ChartColumn, enquiries: MessageCircle, crm: Users, voice: Phone,
}
const TRUST_ICON = [BadgeCheck, ShieldCheck, Leaf]
const YEAR = new Date().getFullYear()     // once, when the page loads, not on every render

export function LandingPage() {
  // Asked once, shared by the header and the hero's and closing panel's "Get started"
  // (lib/getStarted.ts): logged in, they go into the app; not logged in, to the log-in form.
  const [me, setMe] = useMe()
  const getStarted = getStartedTo(me)
  return (
    <div className="min-h-dvh bg-background text-foreground">
      <a href="#main" className="sr-only rounded-md bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50">
        Skip to content
      </a>
      <LandingHeader me={me} onLoggedOut={() => setMe(null)} />
      <main id="main">
        <Hero getStarted={getStarted} />
        <BusinessStrip />
        <HowItWorks />
        <Features />
        <Trust />
        <Questions />
        <Closing getStarted={getStarted} />
      </main>
      <Footer />
    </div>
  )
}

function Hero({ getStarted }: { getStarted: string }) {
  const [first, middle, last] = HERO.title
  return (
    <section className="relative isolate overflow-hidden">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10">
        <div className="glow-blob absolute -top-32 -left-40 size-105 rounded-full bg-leaf-soft blur-3xl" />
        <div className="glow-blob absolute top-40 -right-40 size-115 rounded-full bg-fig-soft/60 blur-3xl" style={{ animationDelay: '-8s' }} />
      </div>
      <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 pt-14 pb-16 sm:px-6 sm:pt-20 lg:grid-cols-[1.1fr_1fr] lg:gap-12 lg:pt-10 lg:pb-24">
        <Reveal>
          <p className="inline-flex rounded-full border border-fig/20 bg-card/70 px-3 py-1 text-xs font-semibold tracking-[0.14em] text-fig uppercase">
            {HERO.eyebrow}
          </p>
          <h1 className="mt-6 font-display text-5xl leading-[1.05] font-bold tracking-tight sm:text-6xl lg:text-7xl">
            {first}<br />
            <span className="text-leaf-ink">{middle}</span> <span className="text-fig">{last}</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-muted-foreground">{HERO.body}</p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Link to={getStarted} className={buttonVariants({ size: 'lg', className: 'group' })}>
              {HERO.primary.label}
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
            </Link>
            <a href={HERO.secondary.href} className={buttonVariants({ variant: 'outline', size: 'lg' })}>{HERO.secondary.label}</a>
          </div>
        </Reveal>
        {/* The demo video, where the example cards and the floating fig were (Sadaf, 18 Nov;
            the log-in and sign-up pages keep those). On a computer the whole video, and the
            line under it, fits on the first screen: its width also follows the screen's
            height, after the header and the space above. On a phone it comes after the
            buttons. The width is never a share of the column on a computer: the browser
            would then size by the media itself (540 px cover, 720 px video) and the video
            moved when it started playing (13 Nov). */}
        <Reveal delay={150}
          className="relative isolate mx-auto w-[min(100%,22rem,calc((100dvh-8rem)*9/16))] lg:w-[min(22rem,calc((100dvh-10.5rem)*9/16))]">
          <div aria-hidden="true" className="pointer-events-none absolute -top-6 -right-20 -z-10 size-72 rounded-full bg-fig-soft/80 blur-2xl" />
          <div aria-hidden="true" className="pointer-events-none absolute -bottom-4 -left-20 -z-10 size-64 rounded-full bg-leaf-soft blur-2xl" />
          <DemoVideo />
        </Reveal>
      </div>
    </section>
  )
}

// Business types scrolling by. The list is drawn twice so the loop has no gap; the second
// copy is hidden from screen readers so each type is read once.
function BusinessStrip() {
  const item = (type: string, i: number) => (
    <li key={`${type}-${i}`} className="shrink-0 rounded-full border bg-card px-5 py-2 text-sm font-medium whitespace-nowrap">{type}</li>
  )
  return (
    <section aria-label="Who FIGGO is for" className="border-y border-border/60 bg-card/40 py-8">
      <p className="text-center text-xs font-semibold tracking-[0.2em] text-muted-foreground uppercase">Made for businesses like yours</p>
      <div className="relative mt-5 overflow-hidden mask-[linear-gradient(to_right,transparent,black_10%,black_90%,transparent)]">
        <div className="marquee flex w-max gap-3">
          <ul className="flex gap-3">{BUSINESS_TYPES.map(item)}</ul>
          <ul className="flex gap-3" aria-hidden="true">{BUSINESS_TYPES.map(item)}</ul>
        </div>
      </div>
    </section>
  )
}

function SectionHead({ id, eyebrow, title, body }: { id: string; eyebrow: string; title: string; body?: string }) {
  return (
    <Reveal className="mx-auto max-w-2xl text-center">
      <p className="text-xs font-semibold tracking-[0.2em] text-muted-foreground uppercase">{eyebrow}</p>
      <h2 id={id} className="mt-3 font-display text-3xl font-bold tracking-tight text-balance sm:text-4xl">{title}</h2>
      {body && <p className="mt-4 text-lg text-muted-foreground">{body}</p>}
    </Reveal>
  )
}

function HowItWorks() {
  return (
    <section id="how-it-works" aria-labelledby="how-heading" className="scroll-mt-20 py-20 sm:py-28">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <SectionHead id="how-heading" eyebrow="How it works" title="You run the business. FIGGO handles the rest." />
        <ol className="mt-14 grid gap-6 md:grid-cols-3">
          {STEPS.map((step, i) => (
            <Reveal as="li" key={step.title} delay={i * 120}
              className="relative rounded-3xl border bg-card p-7 shadow-soft">
              <span className="grid size-11 place-items-center rounded-full bg-primary font-display text-lg font-semibold text-primary-foreground">{i + 1}</span>
              <h3 className="mt-5 font-display text-xl font-semibold">{step.title}</h3>
              <p className="mt-2 leading-relaxed text-muted-foreground">{step.body}</p>
            </Reveal>
          ))}
        </ol>
      </div>
    </section>
  )
}

function StatusChip({ status }: { status: FeatureStatus }) {
  return <Pill tone={status === 'available' ? 'good' : 'attention'}>{STATUS_LABEL[status]}</Pill>
}

function Features() {
  return (
    <section id="features" aria-labelledby="features-heading" className="scroll-mt-20 bg-card/50 py-20 sm:py-28">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <SectionHead id="features-heading" eyebrow="Features" title="One place for your posts, your enquiries and your customers"
          body="FIGGO is in early access. Each feature says whether you can use it yet." />
        <ul className="mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f, i) => {
            const Icon = FEATURE_ICON[f.key] ?? PenLine
            return (
              <Reveal as="li" key={f.key} delay={(i % 3) * 100}
                className="flex flex-col rounded-3xl border bg-card p-6 transition-transform hover:-translate-y-1">
                <div className="flex items-center justify-between gap-3">
                  <span className="grid size-11 place-items-center rounded-2xl bg-leaf-soft text-leaf-ink">
                    <Icon className="size-5" aria-hidden="true" />
                  </span>
                  <StatusChip status={f.status} />
                </div>
                <h3 className="mt-5 font-display text-lg font-semibold">{f.title}</h3>
                <p className="mt-2 leading-relaxed text-muted-foreground">{f.body}</p>
              </Reveal>
            )
          })}
        </ul>
      </div>
    </section>
  )
}

// The deep-green band, like the dark sections of the old landing page.
function Trust() {
  return (
    <section aria-labelledby="trust-heading" className="relative isolate overflow-hidden bg-primary py-20 text-primary-foreground sm:py-24">
      <div aria-hidden="true" className="glow-blob pointer-events-none absolute -top-40 -right-20 -z-10 size-105 rounded-full bg-leaf/25 blur-3xl" />
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <Reveal className="max-w-2xl">
          <p className="text-xs font-semibold tracking-[0.2em] text-primary-foreground/70 uppercase">Built to be trusted</p>
          <h2 id="trust-heading" className="mt-3 font-display text-3xl font-bold tracking-tight sm:text-4xl">Honest marketing, with you in charge.</h2>
        </Reveal>
        <ul className="mt-12 grid gap-8 md:grid-cols-3">
          {TRUST.map((t, i) => {
            const Icon = TRUST_ICON[i % TRUST_ICON.length]
            return (
              <Reveal as="li" key={t.title} delay={i * 120}>
                <span className="grid size-11 place-items-center rounded-full bg-primary-foreground/10">
                  <Icon className="size-5" aria-hidden="true" />
                </span>
                <h3 className="mt-4 font-display text-lg font-semibold">{t.title}</h3>
                <p className="mt-2 leading-relaxed text-primary-foreground/80">{t.body}</p>
              </Reveal>
            )
          })}
        </ul>
      </div>
    </section>
  )
}

function Questions() {
  return (
    <section id="faq" aria-labelledby="faq-heading" className="scroll-mt-20 py-20 sm:py-28">
      <div className="mx-auto max-w-3xl px-4 sm:px-6">
        <SectionHead id="faq-heading" eyebrow="FAQ" title="Questions owners ask us" />
        <div className="mt-12 space-y-3">
          {FAQ.map(item => (
            <Reveal key={item.q}>
              {/* <details> opens and closes without any script, and keyboards and screen readers know it. */}
              <details className="group rounded-2xl border bg-card px-5 py-4 open:shadow-sm">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium [&::-webkit-details-marker]:hidden">
                  {item.q}
                  <ChevronDown className="size-5 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden="true" />
                </summary>
                <p className="mt-3 leading-relaxed text-muted-foreground">{item.a}</p>
              </details>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  )
}

function Closing({ getStarted }: { getStarted: string }) {
  return (
    // In the same content column as every other section (max-w-6xl with px-6 inside it), so
    // the panel's edges line up with the logo, the headings and the footer.
    <section aria-labelledby="closing-heading" className="mx-auto max-w-6xl px-4 pb-20 sm:px-6 sm:pb-28">
      <Reveal className="relative isolate flex flex-col items-start gap-6 overflow-hidden rounded-4xl bg-fig-soft/60 p-8 sm:p-12 lg:flex-row lg:items-center lg:justify-between">
        <div aria-hidden="true" className="absolute -right-16 -bottom-24 -z-10 size-72 rounded-full bg-fig/15 blur-2xl" />
        <div className="max-w-xl">
          <h2 id="closing-heading" className="font-display text-3xl font-bold tracking-tight sm:text-4xl">{CLOSING.title}</h2>
          <p className="mt-3 text-lg text-muted-foreground">{CLOSING.body}</p>
        </div>
        <Link to={getStarted} className={buttonVariants({ size: 'lg', className: 'group h-13 px-7' })}>
          {CLOSING.cta.label}
          <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
        </Link>
      </Reveal>
    </section>
  )
}

function Footer() {
  return (
    <footer className="border-t border-border/60">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-10 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        {/* As wide as the logo, so the line under it can be placed by the logo's width. */}
        <div className="w-fit">
          {/* The full logo already says the tagline, so the line under it doesn't repeat it.
              It starts where the logo's own tagline does: a share of the logo's width, so
              it stays lined up at any size. */}
          <Logo size="footer" />
          <p className="mt-3 text-sm text-muted-foreground"
            style={{ paddingLeft: `${(brand.logo.full.textInset / brand.logo.full.width) * 100}%` }}>
            {brand.description}
          </p>
        </div>
        <nav aria-label="Footer" className="flex gap-6 text-sm font-medium text-muted-foreground">
          <Link to="/login" className="rounded-sm hover:text-foreground">Log in</Link>
          {/* Next to "Log in", the other way in (Kalam, 9 Dec 2026): not "Get started", which
              goes to log-in too when nobody is logged in. */}
          <Link to="/signup" className="rounded-sm hover:text-foreground">Create an account</Link>
        </nav>
      </div>
      <p className="border-t border-border/60 py-5 text-center text-xs text-muted-foreground">© {YEAR} {brand.name}</p>
    </footer>
  )
}
