import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { brand } from '@/config/brand'

const PRINCIPLES = [
  {
    title: 'You stay in charge',
    body: 'Nothing is published without your approval. We do the work; the decisions stay yours.',
  },
  {
    title: 'Honest marketing only',
    body: 'No invented prices, discounts or results. Australian Consumer Law applies to your posts, so it is built into how every post is checked.',
  },
  {
    title: 'Your business, not a template',
    body: 'Posts are written from your suburb, your services and your own photos, so they read like you wrote them on a good day.',
  },
  {
    title: 'Small business first',
    body: 'Made for owners who run the shop, not for marketing teams. If it needs a manual, we have built it wrong.',
  },
]

export function AboutPage() {
  return (
    <>
      <section className="bg-night text-night-ink">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28">
          <p className="text-sm text-night-muted">About {brand.name}</p>
          <h1 className="mt-4 max-w-3xl text-balance text-4xl font-semibold tracking-[-0.035em] sm:text-5xl">
            Every local business deserves a marketing person.
          </h1>
          <p className="mt-6 max-w-2xl text-pretty text-lg leading-relaxed text-night-muted">
            Most small businesses know they should be posting. Few have the time to plan it, write it
            and remember to put it up three times a week. Hiring someone is out of reach for most.
            {` ${brand.name}`} is that person, as software.
          </p>
        </div>
      </section>

      <section className="bg-background">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-24">
          <h2 className="text-2xl font-semibold tracking-[-0.02em]">What we believe</h2>
          <div className="mt-10 grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2">
            {PRINCIPLES.map(p => (
              <div key={p.title} className="bg-card p-6 sm:p-8">
                <h3 className="font-semibold tracking-tight">{p.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{p.body}</p>
              </div>
            ))}
          </div>

          <div className="mt-16 flex flex-col gap-6 rounded-xl border bg-subtle p-6 sm:flex-row sm:items-center sm:justify-between sm:p-8">
            <div>
              <h2 className="text-lg font-semibold tracking-tight">Talk to us</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Questions, feedback or a business you think we should help: <a className="text-foreground underline underline-offset-4" href={`mailto:${brand.contactEmail}`}>{brand.contactEmail}</a>
              </p>
            </div>
            <Link to="/signup" className="inline-flex h-10 shrink-0 items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90">
              Get started <ArrowRight className="size-4" />
            </Link>
          </div>
        </div>
      </section>
    </>
  )
}
