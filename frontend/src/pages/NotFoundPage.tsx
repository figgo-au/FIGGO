import { Link } from 'react-router-dom'
import { ArrowLeft, House } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { buttonVariants } from '@/components/ui/button-variants'
import { APP_HOME } from '@/config/nav'

// An address that isn't a page, in the FIGGO Pro look (9 Dec 2026). The logo on top links
// to the website, like every other page; the two ways out are the website and the app
// (which asks a logged-out visitor to log in first).
export function NotFoundPage() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center bg-background px-4 py-12 text-center text-foreground">
      <Link to="/" className="rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring">
        <Logo className="h-9" />
      </Link>
      <div className="mt-10 w-full max-w-md rounded-lg border bg-card px-6 py-10">
        <p className="text-sm font-medium text-muted-foreground">Page not found</p>
        <h1 className="mt-2 text-2xl leading-tight font-bold sm:text-[28px]">There's nothing at this address.</h1>
        <p className="mt-3 text-muted-foreground">The link may be old, or the address mistyped.</p>
        <div className="mt-8 flex flex-col justify-center gap-2 sm:flex-row">
          <Link to="/" className={buttonVariants()}><ArrowLeft aria-hidden="true" />Go to the website</Link>
          <Link to={APP_HOME} className={buttonVariants({ variant: 'outline' })}><House aria-hidden="true" />Open the app</Link>
        </div>
      </div>
    </main>
  )
}
