import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '@/components/brand/Logo'
import { brand } from '@/config/brand'

// The shared frame for every account screen (sign up now; log in and password reset as
// they arrive): the form on the left, a quiet brand panel on the right on wide screens.
// Carried over from the old branch; the panel's words now come from config/brand.

export function AuthFrame({ title, subtitle, children, footer }:
  { title: string; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <div className="flex flex-col px-4 py-6 sm:px-10">
        <Link to="/" className="self-start rounded-md" aria-label={`${brand.name} home`}><Logo /></Link>
        <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <h1 className="text-2xl font-semibold tracking-[-0.02em]">{title}</h1>
          {subtitle && <p className="mt-2 text-sm text-muted-foreground">{subtitle}</p>}
          <div className="mt-8">{children}</div>
          {footer && <p className="mt-6 text-center text-sm text-muted-foreground">{footer}</p>}
        </main>
      </div>

      <aside className="relative hidden overflow-hidden bg-night p-12 text-night-ink lg:flex lg:flex-col lg:justify-end">
        <div aria-hidden className="glow-blob pointer-events-none absolute -right-40 -top-40 size-[560px] rounded-full bg-brand-bright/25 blur-[120px]" />
        <div aria-hidden className="glow-blob pointer-events-none absolute -bottom-40 -left-20 size-[420px] rounded-full bg-pop/15 blur-[120px]" style={{ animationDelay: '-8s' }} />
        <blockquote className="relative max-w-md">
          <p className="text-2xl font-medium leading-snug tracking-[-0.02em]">{brand.tagline}</p>
          <footer className="mt-6 text-sm text-night-muted">{brand.description}</footer>
        </blockquote>
      </aside>
    </div>
  )
}

export const FormError = ({ children }: { children: ReactNode }) =>
  <p role="alert" className="rounded-md bg-error-soft px-3 py-2.5 text-sm text-destructive">{children}</p>

export const textLink = 'rounded-sm font-medium text-foreground underline-offset-4 hover:underline'
