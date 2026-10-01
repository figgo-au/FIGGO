import { ExternalLink } from 'lucide-react'

// Screens not rebuilt yet. Until they are, the classic app (same account, same data)
// still does everything, so point there rather than leave a dead end.
export function ComingSoon({ title, body }: { title: string; body: string }) {
  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <h1 className="text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">{title}</h1>
      <div className="mt-8 rounded-xl border border-dashed bg-card p-10 text-center">
        <p className="mx-auto max-w-md text-sm text-muted-foreground">{body}</p>
        <a href={import.meta.env.DEV ? 'http://127.0.0.1:8000/' : '/classic'}
          className="mt-5 inline-flex items-center gap-1.5 text-sm font-medium underline-offset-4 hover:underline">
          Open it in the classic app <ExternalLink className="size-3.5" />
        </a>
      </div>
    </div>
  )
}
