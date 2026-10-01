import { Link } from 'react-router-dom'
import {
  ArrowRight, CalendarCheck, Check, ImageIcon, MessageSquareText, PenLine, ShieldCheck, Sparkles,
} from 'lucide-react'
import { brand } from '@/config/brand'
import { ProductPreview } from './ProductPreview'

export function LandingPage() {
  return (
    <>
      <Hero />
      <Industries />
      <HowItWorks />
      <Features />
      <Numbers />
      <Faq />
      <FinalCta />
    </>
  )
}

function Hero() {
  return (
    <section className="relative overflow-hidden bg-night text-night-ink">
      {/* A faint grid and a single soft glow: depth without decoration. */}
      <div aria-hidden className="pointer-events-none absolute inset-0 [background-image:linear-gradient(var(--night-line)_1px,transparent_1px),linear-gradient(90deg,var(--night-line)_1px,transparent_1px)] [background-size:56px_56px] [mask-image:radial-gradient(ellipse_70%_60%_at_50%_0%,black,transparent)]" />
      <div aria-hidden className="pointer-events-none absolute -top-40 left-1/2 h-[480px] w-[900px] -translate-x-1/2 rounded-full bg-[oklch(0.55_0.09_180/0.22)] blur-[120px]" />

      <div className="relative mx-auto max-w-6xl px-4 pt-16 pb-20 sm:px-6 sm:pt-24 md:pb-28">
        <div className="mx-auto max-w-3xl text-center">
          <p className="mb-6 inline-flex items-center gap-2 rounded-full border border-night-line bg-night-raised/60 px-3 py-1 text-xs text-night-muted">
            <span className="size-1.5 rounded-full bg-[oklch(0.74_0.11_180)]" />
            For small businesses in {brand.country}
          </p>
          <h1 className="text-balance text-4xl font-semibold tracking-[-0.035em] sm:text-6xl sm:leading-[1.05]">
            Your social media, planned, written and posted. Every week.
          </h1>
          <p className="mx-auto mt-6 max-w-xl text-pretty text-base leading-relaxed text-night-muted sm:text-lg">
            Tell {brand.name} what you want to promote. It plans the week, writes every post for
            Instagram, Facebook and Google, and publishes each one on time. Nothing goes out until you approve it.
          </p>
          <div className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row">
            <Link to="/signup" className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-md bg-night-ink px-5 text-sm font-medium text-night transition-opacity hover:opacity-90 sm:w-auto">
              Get started <ArrowRight className="size-4" />
            </Link>
            <a href="#how-it-works" className="inline-flex h-11 w-full items-center justify-center rounded-md border border-night-line px-5 text-sm text-night-ink transition-colors hover:bg-night-raised sm:w-auto">
              See how it works
            </a>
          </div>
        </div>

        <div className="relative mx-auto mt-16 max-w-5xl sm:mt-20">
          <ProductPreview />
          <p className="mt-4 text-center text-xs text-night-muted">Illustration of a typical week for a local café.</p>
        </div>
      </div>
    </section>
  )
}

const INDUSTRIES = ['Real estate', 'Cafés', 'Restaurants', 'Trades', 'Beauty', 'Fitness', 'Retail', 'Professional services']

function Industries() {
  return (
    <section className="border-b bg-background">
      <div className="mx-auto flex max-w-6xl flex-col items-center gap-4 px-4 py-10 sm:px-6 md:flex-row md:justify-between">
        <p className="text-sm text-muted-foreground">Written for the way local businesses actually talk</p>
        <ul className="flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm font-medium text-foreground/80">
          {INDUSTRIES.map(i => <li key={i}>{i}</li>)}
        </ul>
      </div>
    </section>
  )
}

function SectionHead({ eyebrow, title, body }: { eyebrow: string; title: string; body?: string }) {
  return (
    <div className="max-w-2xl">
      <p className="text-sm font-medium text-brand">{eyebrow}</p>
      <h2 className="mt-3 text-balance text-3xl font-semibold tracking-[-0.025em] sm:text-4xl">{title}</h2>
      {body && <p className="mt-4 text-pretty text-base leading-relaxed text-muted-foreground">{body}</p>}
    </div>
  )
}

const STEPS = [
  {
    n: '01', title: 'Tell us about your business',
    body: 'Your suburb, what you sell, how you like to sound. About two minutes. Upload your logo and a few photos if you have them.',
  },
  {
    n: '02', title: 'We plan and write the week',
    body: 'Say what you want to promote, in your own words. You get a full week of posts, each written for the platform it goes on.',
  },
  {
    n: '03', title: 'You approve, we publish',
    body: 'Read each post, change anything, approve with a tap. Every post goes out at its scheduled time. Nothing posts without your yes.',
  },
]

function HowItWorks() {
  return (
    <section id="how-it-works" className="scroll-mt-16 bg-background">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28">
        <SectionHead eyebrow="How it works" title="From a sentence to a week of posts" />
        <ol className="mt-12 grid gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-3">
          {STEPS.map(s => (
            <li key={s.n} className="bg-card p-6 sm:p-8">
              <span className="font-mono text-xs text-muted-foreground">{s.n}</span>
              <h3 className="mt-6 text-lg font-semibold tracking-tight">{s.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{s.body}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

const FEATURES = [
  { icon: Sparkles, title: 'Plans whole campaigns', body: 'Open days, new stock, seasonal offers, a just-listed property. One request becomes a week that builds, not seven unrelated posts.' },
  { icon: PenLine, title: 'Writes for each platform', body: 'A caption and hashtags for Instagram, a fuller post for Facebook, a short update for your Google Business Profile.' },
  { icon: ShieldCheck, title: 'Never makes up a price', body: 'It will not invent a price, discount or figure you did not give it. Inventing one can breach Australian Consumer Law, so it is checked before anything is saved.' },
  { icon: ImageIcon, title: 'Uses your own photos', body: 'Your photos and logo come first. Where there is no suitable photo it designs a graphic, and any AI illustration is labelled as one.' },
  { icon: CalendarCheck, title: 'Posts on time, every time', body: 'Drag a post to another day on the calendar. One post per platform per day, so your followers are never flooded.' },
  { icon: MessageSquareText, title: 'Change anything by asking', body: '"Make Thursday shorter." "Mention the long weekend." Edits are a sentence, not a form.' },
]

function Features() {
  return (
    <section id="features" className="scroll-mt-16 border-t bg-subtle">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28">
        <SectionHead
          eyebrow="Features"
          title="The work of a marketing person, without the hire"
          body="Built for owners who know they should be posting, and never have the time."
        />
        <div className="mt-12 grid gap-x-10 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(f => (
            <div key={f.title}>
              <span className="inline-flex size-9 items-center justify-center rounded-lg border bg-card text-brand">
                <f.icon className="size-[18px]" aria-hidden />
              </span>
              <h3 className="mt-5 font-semibold tracking-tight">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{f.body}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

// Every number here is either something the product does (checkable in the app) or an
// estimate that says it is one and shows its working. No invented customer results.
const NUMBERS = [
  { value: '14', label: 'posts written for your first two weeks', note: 'Ready the day you sign up.' },
  { value: '3', label: 'platforms from one approval', note: 'Instagram, Facebook and Google Business Profile.' },
  { value: '1 tap', label: 'to approve a post', note: 'Or a whole week at once.' },
  { value: '~15 hrs', label: 'a month back', note: 'Estimate*', estimate: true },
]

function Numbers() {
  return (
    <section className="border-t bg-background">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-24">
        <div className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-4">
          {NUMBERS.map(n => (
            <div key={n.label} className="bg-card p-6 sm:p-8">
              <p className="text-4xl font-semibold tracking-[-0.03em] tabular-nums">{n.value}</p>
              <p className="mt-2 text-sm font-medium">{n.label}</p>
              <p className="mt-1 text-sm text-muted-foreground">{n.note}</p>
            </div>
          ))}
        </div>
        <p className="mt-4 text-xs leading-relaxed text-muted-foreground">
          * Our estimate, not a measured result. It assumes one post a day and about 30 minutes to plan,
          write, find a picture for and schedule each post by hand. Your time saved will depend on how you post today.
        </p>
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
        <div className="divide-y rounded-xl border bg-card">
          {FAQS.map(f => (
            <details key={f.q} className="group px-5 py-1 sm:px-6">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-left font-medium [&::-webkit-details-marker]:hidden">
                {f.q}
                <span aria-hidden className="text-muted-foreground transition-transform group-open:rotate-45">+</span>
              </summary>
              <p className="pb-5 text-sm leading-relaxed text-muted-foreground">{f.a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  )
}

function FinalCta() {
  return (
    <section className="bg-night text-night-ink">
      <div className="mx-auto flex max-w-6xl flex-col items-start gap-8 px-4 py-20 sm:px-6 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-3xl font-semibold tracking-[-0.025em] sm:text-4xl">Get your first two weeks written today.</h2>
          <ul className="mt-5 flex flex-col gap-2 text-sm text-night-muted sm:flex-row sm:gap-6">
            {['Set up in about two minutes', 'Approve before anything posts', 'Edit anything before it posts'].map(t => (
              <li key={t} className="flex items-center gap-2"><Check className="size-4 text-[oklch(0.74_0.11_180)]" aria-hidden />{t}</li>
            ))}
          </ul>
        </div>
        <Link to="/signup" className="inline-flex h-11 items-center gap-2 rounded-md bg-night-ink px-5 text-sm font-medium text-night transition-opacity hover:opacity-90">
          Get started <ArrowRight className="size-4" />
        </Link>
      </div>
    </section>
  )
}
