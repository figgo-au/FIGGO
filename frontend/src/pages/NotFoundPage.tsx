import { Link } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button-variants'
import { brand } from '@/config/brand'

// The FIGGO logo on top, like every other page, linking home. (The landing-page branch,
// PR #10, has a fuller version of this page in its own theme; when both reach main, keep
// that one.)
export function NotFoundPage() {
  return (
    <main className="relative isolate flex min-h-svh flex-col items-center justify-center overflow-hidden bg-background px-4 text-center text-foreground">
      <div aria-hidden="true" className="glow-blob pointer-events-none absolute top-1/4 left-1/2 -z-10 size-105 -translate-x-1/2 rounded-full bg-fig-soft/60 blur-3xl" />
      <img src={brand.logo.mark.src} width={brand.logo.mark.width} height={brand.logo.mark.height} alt=""
        className="float-slow h-auto w-24" />
      <p className="mt-8 text-xs font-semibold tracking-[0.2em] text-fig uppercase">Page not found</p>
      <h1 className="mt-3 text-3xl font-bold sm:text-4xl">There's nothing at this address.</h1>
      <p className="mt-3 max-w-md text-muted-foreground">The link may be old, or the address mistyped.</p>
      <Link to="/" className={buttonVariants({ size: 'lg', className: 'mt-8' })}>
        <ArrowLeft aria-hidden="true" />Go to the home page
      </Link>
    </main>
  )
}
