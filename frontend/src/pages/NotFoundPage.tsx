import { Link } from 'react-router-dom'
import { Logo } from '@/components/brand/Logo'
import { brand } from '@/config/brand'

// The FIGGO logo on top, like every other page, linking home. (The landing-page branch,
// PR #10, has a fuller version of this page in its own theme; when both reach main, keep
// that one.)
export function NotFoundPage() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-4 px-4 text-center">
      <Link to="/" aria-label={`${brand.name} home`} className="mb-4 rounded-md"><Logo size="large" /></Link>
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="text-muted-foreground">There's nothing at this address yet.</p>
      <Link to="/" className="rounded-sm font-medium text-brand underline-offset-4 hover:underline">
        Go to the home page
      </Link>
    </main>
  )
}
