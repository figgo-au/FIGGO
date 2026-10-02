import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '@/components/brand/Logo'
import { brand } from '@/config/brand'

// The shared frame for every account screen (log in, sign up, forgotten password, new
// password): the form on the left, a quiet brand panel on the right on wide screens.

export function AuthFrame({ title, subtitle, children, footer }:
  { title: string; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <div className="flex flex-col px-4 py-6 sm:px-10">
        <Link to="/" className="self-start" aria-label={`${brand.name} home`}><Logo /></Link>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <h1 className="text-2xl font-semibold tracking-[-0.02em]">{title}</h1>
          {subtitle && <p className="mt-2 text-sm text-muted-foreground">{subtitle}</p>}
          <div className="mt-8">{children}</div>
          {footer && <p className="mt-6 text-center text-sm text-muted-foreground">{footer}</p>}
        </div>
      </div>

      <aside className="relative hidden overflow-hidden bg-night p-12 text-night-ink lg:flex lg:flex-col lg:justify-end">
        <div aria-hidden className="glow-blob pointer-events-none absolute -right-40 -top-40 size-[560px] rounded-full bg-brand-bright/25 blur-[120px]" />
        <div aria-hidden className="glow-blob pointer-events-none absolute -bottom-40 -left-20 size-[420px] rounded-full bg-pop/15 blur-[120px]" style={{ animationDelay: '-8s' }} />
        <blockquote className="relative max-w-md">
          <p className="text-2xl font-medium leading-snug tracking-[-0.02em]">
            Plan the week, write every post, publish on time. You just approve.
          </p>
          <footer className="mt-6 text-sm text-night-muted">{brand.tagline}</footer>
        </blockquote>
      </aside>
    </div>
  )
}

export const FormError = ({ children }: { children: ReactNode }) =>
  <p role="alert" className="rounded-md bg-st-failed-soft px-3 py-2.5 text-sm text-st-failed">{children}</p>

export const FormNotice = ({ children }: { children: ReactNode }) =>
  <p role="status" className="rounded-md bg-brand-soft px-3 py-2.5 text-sm text-brand">{children}</p>

export const textLink = 'font-medium text-foreground underline-offset-4 hover:underline'
