import { Link } from 'react-router-dom'

export function NotFoundPage() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="text-muted-foreground">There's nothing at this address yet.</p>
      <Link to="/" className="rounded-sm font-medium text-brand underline-offset-4 hover:underline">
        Go to the home page
      </Link>
    </main>
  )
}
