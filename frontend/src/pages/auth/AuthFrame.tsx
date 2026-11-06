import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '@/components/brand/Logo'
import { brand } from '@/config/brand'

// The shared frame for every account screen (sign up, log in; password reset as it
// arrives): the form on the left, and on wide screens the deep-green brand panel on the
// right, like the landing page's green band, with FIGGO's fig floating in it. Always light:
// these pages are part of the brand's first impression (DESIGN.md, "Dark theme").

export function AuthFrame({ title, subtitle, children, footer }:
  { title: string; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-dvh bg-background text-foreground lg:grid-cols-2">
      <div className="relative isolate flex flex-col overflow-hidden px-4 py-6 sm:px-10">
        {/* The landing page's soft leaf glow, faint, so the form side isn't flat. */}
        <div aria-hidden="true" className="glow-blob pointer-events-none absolute -top-40 -left-48 -z-10 size-105 rounded-full bg-leaf-soft/70 blur-3xl" />
        <Link to="/" className="self-start rounded-md" aria-label={`${brand.name} home`}><Logo /></Link>
        <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <h1 className="text-3xl font-bold">{title}</h1>
          {subtitle && <p className="mt-2 text-muted-foreground">{subtitle}</p>}
          <div className="mt-8">{children}</div>
          {footer && <p className="mt-6 text-center text-sm text-muted-foreground">{footer}</p>}
        </main>
      </div>

      <aside className="relative isolate hidden overflow-hidden bg-primary p-12 text-primary-foreground lg:flex lg:flex-col lg:justify-end">
        <div aria-hidden="true" className="glow-blob pointer-events-none absolute -top-40 -right-32 -z-10 size-140 rounded-full bg-leaf/30 blur-[120px]" />
        <div aria-hidden="true" className="glow-blob pointer-events-none absolute -bottom-40 -left-20 -z-10 size-105 rounded-full bg-fig/30 blur-[120px]" style={{ animationDelay: '-8s' }} />
        <img src={brand.logo.mark.src} width={brand.logo.mark.width} height={brand.logo.mark.height} alt=""
          className="float-slow absolute top-[18%] right-[14%] h-auto w-36 drop-shadow-[0_24px_40px_rgb(0_0_0/0.25)]" />
        <blockquote className="relative max-w-md">
          <p className="font-display text-4xl leading-tight font-bold">{brand.tagline}</p>
          <footer className="mt-5 text-lg text-primary-foreground/80">{brand.description}</footer>
        </blockquote>
      </aside>
    </div>
  )
}

export const FormError = ({ children }: { children: ReactNode }) =>
  <p role="alert" className="rounded-xl bg-error-soft px-4 py-3 text-sm text-destructive">{children}</p>

export const textLink = 'rounded-sm font-medium text-primary underline-offset-4 hover:underline'
