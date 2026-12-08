import { useEffect, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Logo } from '@/components/brand/Logo'
import { LandingHeader } from '@/components/landing/LandingHeader'
import { brand } from '@/config/brand'
import { NAV } from '@/content/landing'
import type { Me } from '@/lib/getStarted'

// The frame of the public website's pages (the landing page, the Loss Calculator): the
// "FIGGO Pro" colours (.theme-pro in index.css), a skip link, the header, the page, and
// the footer in columns, as on the old branch (v1/frontend/src/pages/marketing/
// MarketingLayout.tsx). Who is logged in is asked by the page (lib/useMe.ts), which shares
// the answer with its own "Get started" buttons.

const YEAR = new Date().getFullYear()     // once, when the page loads, not on every render

export function PublicPage({ me, onLoggedOut, children }:
  { me: Me | null | undefined; onLoggedOut: () => void; children: ReactNode }) {
  useScrollToSection()
  return (
    <div className="theme-pro min-h-dvh bg-background text-foreground">
      <a href="#main" className="sr-only rounded-md bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50">
        Skip to content
      </a>
      <LandingHeader me={me} onLoggedOut={onLoggedOut} />
      <main id="main">{children}</main>
      <Footer />
    </div>
  )
}

// The menu's links are "/#faq" and the like, so they work from any public page. The section
// is drawn by the app after the page loads, too late for the browser's own jump, and moving
// within the app doesn't jump at all: so look for it here whenever the address changes (the
// old branch's layout did the same). With no section named, start at the top of the page.
function useScrollToSection() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (!hash) { window.scrollTo(0, 0); return }
    // decodeURIComponent: an id is matched as written, not as the address encodes it.
    document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView()
  }, [pathname, hash])
}

// Columns, as on the old page: the logo, the website's pages, and the ways in.
function Footer() {
  return (
    <footer className="border-t bg-card">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 md:grid-cols-[2fr_1fr_1fr]">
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
        <FooterColumn title="Product" links={NAV.map(n => [n.to, n.label])} />
        {/* "Create an account" next to "Log in", the other way in (Kalam, 9 Dec 2026): not
            "Get started", which goes to log-in too when nobody is logged in. */}
        <FooterColumn title="Account" links={[['/login', 'Log in'], ['/signup', 'Create an account']]} />
      </div>
      <p className="border-t py-5 text-center text-xs text-muted-foreground">© {YEAR} {brand.name}</p>
    </footer>
  )
}

function FooterColumn({ title, links }: { title: string; links: [string, string][] }) {
  return (
    <nav aria-label={title}>
      <h2 className="font-sans text-sm font-semibold">{title}</h2>
      <ul className="mt-3 space-y-0.5 text-sm text-muted-foreground">
        {links.map(([to, label]) => (
          <li key={to}><Link to={to} className="inline-block rounded-sm py-1.5 hover:text-foreground">{label}</Link></li>
        ))}
      </ul>
    </nav>
  )
}
