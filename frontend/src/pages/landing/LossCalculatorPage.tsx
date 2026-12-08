import { Link } from 'react-router-dom'
import { ArrowRight, Calculator } from 'lucide-react'
import { LossCalculator } from '@/components/landing/LossCalculator'
import { PublicPage } from '@/components/landing/PublicPage'
import { buttonVariants } from '@/components/ui/button-variants'
import { brand } from '@/config/brand'
import { getStartedTo } from '@/lib/getStarted'
import { useMe } from '@/lib/useMe'
import { CLOSING, LOSS } from '@/content/landing'

// The Loss Calculator's own page, /loss-calculator, linked from the public menu and footer
// as on the old branch (v1/frontend/src/pages/marketing/LossCalculatorPage.tsx; Kalam,
// 9 Dec 2026). Public: no log-in, nothing sent anywhere. The calculator and its rules are
// components/landing/LossCalculator.tsx and lib/lossCalculator.ts.

export function LossCalculatorPage() {
  const [me, setMe] = useMe()
  return (
    <PublicPage me={me} onLoggedOut={() => setMe(null)}>
      <section className="relative isolate overflow-hidden border-b bg-card">
        {/* The landing page's faint grid, fading out. */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 bg-[linear-gradient(var(--border)_1px,transparent_1px),linear-gradient(90deg,var(--border)_1px,transparent_1px)] bg-size-[56px_56px] mask-[radial-gradient(ellipse_60%_80%_at_20%_0%,black,transparent)]" />
        <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6 sm:py-20">
          <p className="inline-flex items-center gap-2 text-sm font-semibold text-leaf-ink">
            <Calculator className="size-4" aria-hidden="true" />{LOSS.eyebrow}
          </p>
          <h1 className="mt-4 max-w-3xl font-display text-4xl font-bold tracking-tight text-balance sm:text-5xl">{LOSS.title}</h1>
          <p className="mt-5 max-w-2xl text-lg leading-relaxed text-pretty text-muted-foreground">{LOSS.body}</p>
        </div>
      </section>

      <section aria-label="The calculator" className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16">
        <LossCalculator />
      </section>

      <section aria-labelledby="calc-closing" className="mx-auto max-w-6xl px-4 pb-20 sm:px-6 sm:pb-28">
        <div className="flex flex-col items-start gap-6 rounded-xl bg-primary px-6 py-10 text-primary-foreground sm:px-10 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-xl">
            <h2 id="calc-closing" className="font-display text-2xl font-bold tracking-tight sm:text-3xl">Spend that time on the business instead.</h2>
            <p className="mt-2 text-primary-foreground/80">{brand.name} plans and writes your posts, and publishes them once you approve.</p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link to="/#how-it-works"
              className="inline-flex h-12 items-center rounded-lg border border-primary-foreground/30 px-6 font-medium hover:bg-primary-foreground/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-card">
              How it works
            </Link>
            <Link to={getStartedTo(me)}
              className={buttonVariants({ size: 'lg', className: 'group rounded-lg bg-card text-primary hover:bg-card/90 focus-visible:outline-card' })}>
              {CLOSING.cta.label}
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </section>
    </PublicPage>
  )
}
