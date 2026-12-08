import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '@/components/brand/Logo'
import { HeroPreview } from '@/components/landing/HeroPreview'
import { brand } from '@/config/brand'

// The shared frame for every account screen (sign up, log in; password reset as it
// arrives): the form on the left, and on wide screens a soft panel on the right with the
// picture of FIGGO that used to top the landing page (the fig and the example cards; the
// landing page has the demo video there since 18 Nov) and the tagline under it,
// all on one column. No big green surface (Kalam, 7 Nov: the green panel, like the green
// sidebar, was too heavy, and the fig floated aligned to nothing). Always light: these pages
// are part of the brand's first impression (DESIGN.md, "Dark theme").
//
// In the "FIGGO Pro" look, like the landing page (Kalam, 9 Dec 2026): .theme-pro colours,
// and D's corners on the form's boxes and buttons, set here so the forms don't each repeat
// them. Until the app itself is rebuilt in this look, the shared parts keep the app's
// rounder corners; once it is, these overrides go.
const PRO_CORNERS = '[&_[data-slot=button]]:rounded-lg [&_[data-slot=input]]:rounded-md'

export function AuthFrame({ title, subtitle, children, footer }:
  { title: string; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="theme-pro grid min-h-dvh bg-background text-foreground lg:grid-cols-2">
      <div className="relative isolate flex flex-col overflow-hidden px-4 py-6 sm:px-10">
        {/* The landing page's soft leaf glow, faint, so the form side isn't flat. */}
        <div aria-hidden="true" className="glow-blob pointer-events-none absolute -top-40 -left-48 -z-10 size-105 rounded-full bg-leaf-soft/70 blur-3xl" />
        <Link to="/" className="self-start rounded-md" aria-label={`${brand.name} home`}><Logo /></Link>
        <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <h1 className="text-3xl font-bold">{title}</h1>
          {subtitle && <p className="mt-2 text-muted-foreground">{subtitle}</p>}
          <div className={`mt-8 ${PRO_CORNERS}`}>{children}</div>
          {footer && <p className="mt-6 text-center text-sm text-muted-foreground">{footer}</p>}
        </main>
      </div>

      <aside className="hidden p-3 lg:block">
        <div className="relative isolate flex h-full flex-col items-center justify-center overflow-hidden rounded-xl border bg-card px-12 py-10">
          {/* The landing page's faint grid, fading out from the top. */}
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 bg-[linear-gradient(var(--border)_1px,transparent_1px),linear-gradient(90deg,var(--border)_1px,transparent_1px)] bg-size-[56px_56px] mask-[radial-gradient(ellipse_80%_60%_at_50%_0%,black,transparent)]" />
          <div className="w-full max-w-md">
            <HeroPreview />
            <p className="mt-10 font-display text-3xl leading-tight font-bold">{brand.tagline}</p>
            <p className="mt-3 text-lg text-muted-foreground">{brand.description}</p>
          </div>
        </div>
      </aside>
    </div>
  )
}

export const FormError = ({ children }: { children: ReactNode }) =>
  <p role="alert" className="rounded-md bg-error-soft px-4 py-3 text-sm text-destructive">{children}</p>

export const textLink = 'rounded-sm font-medium text-primary underline-offset-4 hover:underline'
