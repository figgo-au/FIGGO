import { Link } from 'react-router-dom'
import {
  ArrowRight, BadgeCheck, Calculator, ChartColumn, Check, MessageCircle, Package, PenLine, Phone, Plus,
  ShieldCheck, Users, type LucideIcon,
} from 'lucide-react'
import { DemoVideo } from '@/components/landing/DemoVideo'
import { PublicPage } from '@/components/landing/PublicPage'
import { Reveal } from '@/components/landing/Reveal'
import { ApproveArt, DraftArt, ProfileArt } from '@/components/landing/StepArt'
import { buttonVariants } from '@/components/ui/button-variants'
import { Pill } from '@/components/ui/pill'
import { getStartedTo } from '@/lib/getStarted'
import { useMe } from '@/lib/useMe'
import {
  BUSINESS_TYPES, CLOSING, FAQ, FEATURES, HERO, LOSS, LOSS_CALCULATOR_PAGE, STATUS_LABEL, STEPS, TRUST, type FeatureStatus,
} from '@/content/landing'

// The landing page at "/", in the "FIGGO Pro" look (Kalam, 9 Dec 2026: direction D of the
// design lab; its colours are .theme-pro in index.css). The words are in content/landing.ts;
// this file only lays them out. The structure follows the old branch's landing page
// (v1/frontend/src/pages/marketing/LandingPage.tsx): hero, who it's for, how it works as
// alternating rows with a picture each, features, a panel pointing to the Loss Calculator
// (its own page, as there), trust, FAQ beside its heading, a closing panel. The header and
// the footer are PublicPage's. The demo video stays beside the headline (Sadaf, 18 Nov).

const FEATURE_ICON: Record<string, LucideIcon> = {
  posts: PenLine, listings: Package, insights: ChartColumn, enquiries: MessageCircle, crm: Users, voice: Phone,
}
const TRUST_ICON = [BadgeCheck, ShieldCheck, Check]
const STEP_ART = [ProfileArt, DraftArt, ApproveArt]

// Buttons on the public pages have the "FIGGO Pro" corners, not the app's pills.
const button = (variant: 'default' | 'outline' = 'default') =>
  buttonVariants({ variant, size: 'lg', className: 'group rounded-lg' })

export function LandingPage() {
  // Asked once, shared by the header and the hero's and closing panel's "Get started"
  // (lib/getStarted.ts): logged in, they go into the app; not logged in, to the log-in form.
  const [me, setMe] = useMe()
  const getStarted = getStartedTo(me)
  return (
    <PublicPage me={me} onLoggedOut={() => setMe(null)}>
      <Hero getStarted={getStarted} />
      <BusinessStrip />
      <HowItWorks />
      <Features />
      <CalculatorPanel />
      <Trust />
      <Questions />
      <Closing getStarted={getStarted} />
    </PublicPage>
  )
}

function Hero({ getStarted }: { getStarted: string }) {
  const [first, middle, last] = HERO.title
  return (
    <section className="relative isolate overflow-hidden">
      {/* A faint grid fading out from the top, and slow glows (the old hero's backdrop, in
          the light theme). */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute inset-0 bg-[linear-gradient(var(--border)_1px,transparent_1px),linear-gradient(90deg,var(--border)_1px,transparent_1px)] bg-size-[56px_56px] mask-[radial-gradient(ellipse_70%_60%_at_30%_0%,black,transparent)]" />
        <div className="glow-blob absolute -top-40 -left-32 size-105 rounded-full bg-leaf-soft blur-3xl" />
        <div className="glow-blob absolute top-24 -right-40 size-96 rounded-full bg-fig-soft blur-3xl" style={{ animationDelay: '-8s' }} />
      </div>
      <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 pt-12 pb-16 sm:px-6 sm:pt-16 lg:grid-cols-[1.1fr_1fr] lg:gap-12 lg:pt-10 lg:pb-20">
        <Reveal>
          <p className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs font-medium text-muted-foreground">
            <span aria-hidden="true" className="relative flex size-1.5">
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-leaf opacity-60" />
              <span className="relative size-1.5 rounded-full bg-leaf-ink" />
            </span>
            {HERO.eyebrow}
          </p>
          <h1 className="mt-6 font-display text-5xl leading-[1.05] font-bold tracking-tight sm:text-6xl lg:text-7xl">
            {first}<br />
            <span className="text-leaf-ink">{middle}</span> <span className="text-fig">{last}</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-muted-foreground">{HERO.body}</p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Link to={getStarted} className={button()}>
              {HERO.primary.label}
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
            </Link>
            <a href={HERO.secondary.href} className={button('outline')}>{HERO.secondary.label}</a>
          </div>
          <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted-foreground">
            {HERO.points.map(p => (
              <li key={p} className="flex items-center gap-2"><Check className="size-4 text-leaf-ink" aria-hidden="true" />{p}</li>
            ))}
          </ul>
        </Reveal>
        {/* The demo video. On a computer the whole video, and the line under it, fits on the
            first screen: its width also follows the screen's height, after the header and
            the space above. On a phone it comes after the buttons. The width is never a
            share of the column on a computer: the browser would then size by the media
            itself and the video moved when it started playing (13 Nov). */}
        <Reveal delay={150}
          className="relative isolate mx-auto w-[min(100%,22rem,calc((100dvh-8rem)*9/16))] lg:w-[min(22rem,calc((100dvh-10.5rem)*9/16))]">
          <DemoVideo />
        </Reveal>
      </div>
    </section>
  )
}

// Business types sliding by, as on the old page: words with a dot between, not boxes. The
// list is drawn twice so the loop has no gap; the second copy is hidden from screen readers.
function BusinessStrip() {
  const row = BUSINESS_TYPES.map(type => (
    <li key={type} className="flex shrink-0 items-center gap-10 text-sm font-medium whitespace-nowrap text-foreground/75">
      {type}<span aria-hidden="true" className="size-1 rounded-full bg-input" />
    </li>
  ))
  return (
    <section aria-label="Who FIGGO is for" className="border-y bg-card py-7">
      <p className="text-center text-xs font-semibold tracking-[0.18em] text-muted-foreground uppercase">Made for businesses like yours</p>
      <div className="mt-5 overflow-hidden mask-[linear-gradient(to_right,transparent,black_10%,black_90%,transparent)]">
        <div className="marquee flex w-max gap-10 pr-10">
          <ul className="flex gap-10">{row}</ul>
          <ul className="flex gap-10" aria-hidden="true">{row}</ul>
        </div>
      </div>
    </section>
  )
}

function SectionHead({ id, eyebrow, title, body, center = true }: { id: string; eyebrow: string; title: string; body?: string; center?: boolean }) {
  return (
    <Reveal className={center ? 'mx-auto max-w-2xl text-center' : 'max-w-xl'}>
      <p className="text-sm font-semibold text-leaf-ink">{eyebrow}</p>
      <h2 id={id} className="mt-3 font-display text-3xl font-bold tracking-tight text-balance sm:text-4xl">{title}</h2>
      {body && <p className="mt-4 text-lg leading-relaxed text-pretty text-muted-foreground">{body}</p>}
    </Reveal>
  )
}

// Each step beside its picture, sides alternating (the old page's "Showcase").
function HowItWorks() {
  return (
    <section id="how-it-works" aria-labelledby="how-heading" className="scroll-mt-20 py-20 sm:py-28">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <SectionHead id="how-heading" eyebrow="How it works" title="You run the business. FIGGO handles the rest." />
        <ol className="mt-16 space-y-20 sm:mt-20 sm:space-y-24">
          {STEPS.map((step, i) => {
            const Art = STEP_ART[i % STEP_ART.length]
            const flip = i % 2 === 1
            return (
              // grid-cols-1 (minmax(0, 1fr)) on phones, so a picture's one-line rows shrink to
              // the screen instead of widening the column past it.
              <li key={step.title} className="grid grid-cols-1 items-center gap-10 md:grid-cols-2 md:gap-16">
                <Reveal className={flip ? 'md:order-2' : undefined}>
                  <span className="inline-flex rounded-md bg-leaf-soft px-2.5 py-1 text-xs font-semibold text-leaf-ink">Step {i + 1}</span>
                  <h3 className="mt-5 font-display text-2xl font-semibold sm:text-3xl">{step.title}</h3>
                  <p className="mt-4 text-lg leading-relaxed text-pretty text-muted-foreground">{step.body}</p>
                  <ul className="mt-6 space-y-2.5">
                    {step.points.map(p => (
                      <li key={p} className="flex items-start gap-2.5">
                        <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground">
                          <Check className="size-3" strokeWidth={3} aria-hidden="true" />
                        </span>
                        {p}
                      </li>
                    ))}
                  </ul>
                </Reveal>
                <Reveal delay={120} className={flip ? 'md:order-1' : undefined}><Art /></Reveal>
              </li>
            )
          })}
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
    <section id="features" aria-labelledby="features-heading" className="scroll-mt-20 border-y bg-card py-20 sm:py-28">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <SectionHead id="features-heading" eyebrow="Features" title="One place for your posts, your enquiries and your customers"
          body="FIGGO is in early access. Each feature says whether you can use it yet." />
        <ul className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f, i) => {
            const Icon = FEATURE_ICON[f.key] ?? PenLine
            return (
              <Reveal as="li" key={f.key} delay={(i % 3) * 100}
                className="flex flex-col rounded-lg border bg-background p-6 transition-colors hover:border-input">
                <div className="flex items-center justify-between gap-3">
                  <span className="grid size-10 place-items-center rounded-md bg-leaf-soft text-leaf-ink">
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

// Points to the Loss Calculator's own page (pages/landing/LossCalculatorPage.tsx).
function CalculatorPanel() {
  return (
    <section aria-labelledby="loss-heading" className="py-20 sm:py-24">
      <Reveal className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="flex flex-col items-start gap-6 rounded-xl border bg-card p-6 sm:p-10 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-5">
            <span className="grid size-12 shrink-0 place-items-center rounded-lg bg-fig-soft text-fig">
              <Calculator className="size-6" aria-hidden="true" />
            </span>
            <div className="max-w-2xl">
              <p className="text-sm font-semibold text-leaf-ink">{LOSS.eyebrow}</p>
              <h2 id="loss-heading" className="mt-1 font-display text-2xl font-bold tracking-tight sm:text-3xl">{LOSS.title}</h2>
              <p className="mt-2 leading-relaxed text-muted-foreground">{LOSS.teaser}</p>
            </div>
          </div>
          <Link to={LOSS_CALCULATOR_PAGE} className={button('outline')}>
            {LOSS.open}
            <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
          </Link>
        </div>
      </Reveal>
    </section>
  )
}

function Trust() {
  return (
    <section aria-labelledby="trust-heading" className="border-t bg-card py-20 sm:py-28">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <SectionHead id="trust-heading" eyebrow="Built to be trusted" title="Honest marketing, with you in charge." center={false} />
        <ul className="mt-12 grid gap-4 md:grid-cols-3">
          {TRUST.map((t, i) => {
            const Icon = TRUST_ICON[i % TRUST_ICON.length]
            return (
              <Reveal as="li" key={t.title} delay={i * 100} className="rounded-lg border bg-background p-6">
                <span className="grid size-10 place-items-center rounded-md bg-primary text-primary-foreground">
                  <Icon className="size-5" aria-hidden="true" />
                </span>
                <h3 className="mt-5 font-display text-lg font-semibold">{t.title}</h3>
                <p className="mt-2 leading-relaxed text-muted-foreground">{t.body}</p>
              </Reveal>
            )
          })}
        </ul>
      </div>
    </section>
  )
}

// The heading on the left and the questions on the right, as on the old page.
function Questions() {
  return (
    <section id="faq" aria-labelledby="faq-heading" className="scroll-mt-20 border-t py-20 sm:py-28">
      <div className="mx-auto grid max-w-6xl gap-12 px-4 sm:px-6 lg:grid-cols-[1fr_1.4fr]">
        <SectionHead id="faq-heading" eyebrow="FAQ" title="Questions owners ask us" center={false} />
        <Reveal delay={100} className="divide-y rounded-lg border bg-card">
          {FAQ.map(item => (
            // <details> opens and closes without any script, and keyboards and screen readers know it.
            <details key={item.q} className="group px-5 sm:px-6">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 font-medium hover:text-primary [&::-webkit-details-marker]:hidden">
                {item.q}
                <span aria-hidden="true" className="grid size-6 shrink-0 place-items-center rounded-full bg-muted text-muted-foreground transition-transform group-open:rotate-45 group-open:bg-primary group-open:text-primary-foreground">
                  <Plus className="size-3.5" />
                </span>
              </summary>
              <p className="pb-5 leading-relaxed text-muted-foreground">{item.a}</p>
            </details>
          ))}
        </Reveal>
      </div>
    </section>
  )
}

function Closing({ getStarted }: { getStarted: string }) {
  return (
    // In the same content column as every other section, so the panel's edges line up with
    // the logo, the headings and the footer.
    <section aria-labelledby="closing-heading" className="mx-auto max-w-6xl px-4 pb-20 sm:px-6 sm:pb-28">
      <Reveal className="relative isolate overflow-hidden rounded-xl bg-primary px-6 py-14 text-primary-foreground sm:px-12 sm:py-16">
        <div aria-hidden="true" className="glow-blob absolute -top-32 -right-16 -z-10 size-96 rounded-full bg-leaf/30 blur-3xl" />
        <div aria-hidden="true" className="absolute -bottom-32 -left-16 -z-10 size-80 rounded-full bg-fig/30 blur-3xl" />
        <div className="flex flex-col items-start gap-8 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-xl">
            <h2 id="closing-heading" className="font-display text-3xl font-bold tracking-tight sm:text-4xl">{CLOSING.title}</h2>
            <p className="mt-3 text-lg text-primary-foreground/80">{CLOSING.body}</p>
          </div>
          <Link to={getStarted}
            className="group inline-flex h-12 shrink-0 items-center gap-2 rounded-lg bg-card px-6 font-semibold text-primary transition-transform hover:-translate-y-0.5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-card">
            {CLOSING.cta.label}
            <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
          </Link>
        </div>
      </Reveal>
    </section>
  )
}
