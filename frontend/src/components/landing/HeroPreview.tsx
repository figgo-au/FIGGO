import type { ReactNode } from 'react'
import { Check, Inbox, PenLine, Plus } from 'lucide-react'
import { FacebookMark, InstagramMark } from '@/components/landing/SocialMarks'

// Floating "app preview" cards beside the headline, after Sadaf's samples. Decoration: the
// headline says what FIGGO does, so these are hidden from screen readers. They show what
// FIGGO will look like, with made-up example words and no numbers, and say "Example".
export function HeroPreview() {
  return (
    <div aria-hidden="true" className="relative mx-auto h-120 w-full max-w-md select-none">
      {/* Soft fig and leaf shapes behind the cards. */}
      <div className="absolute top-6 right-0 size-72 rounded-full bg-fig-soft/80 blur-2xl" />
      <div className="absolute bottom-0 left-2 size-64 rounded-full bg-leaf-soft blur-2xl" />
      <FigShape className="float-slow absolute top-0 right-4 w-32 opacity-90 sm:w-36" />

      <Card className="float absolute top-8 left-0 w-60">
        <p className="font-display text-[15px] font-semibold">Your business</p>
        <p className="text-sm text-muted-foreground">All in one place</p>
        <div className="mt-3 flex items-center gap-2">
          <InstagramMark className="size-8" />
          <FacebookMark className="size-8" />
          <span className="grid size-8 place-items-center rounded-full border border-dashed border-border text-muted-foreground">
            <Plus className="size-4" />
          </span>
        </div>
      </Card>

      <Card className="float-slow absolute top-40 right-0 w-64 [animation-delay:-2s]">
        <div className="flex items-center justify-between">
          <p className="flex items-center gap-1.5 text-sm font-medium"><PenLine className="size-4 text-leaf-ink" /> Post ready to approve</p>
          <ExampleTag />
        </div>
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">Fresh sourdough, out of the oven this morning. Come by before it's gone.</p>
        <div className="mt-3 flex gap-2">
          <span className="inline-flex items-center gap-1 rounded-full bg-primary px-3 py-1 text-xs font-medium text-primary-foreground"><Check className="size-3.5" /> Approve</span>
          <span className="rounded-full border px-3 py-1 text-xs font-medium">Edit</span>
        </div>
      </Card>

      <Card className="float absolute bottom-0 left-2 w-60 [animation-delay:-4s]">
        <div className="flex items-center justify-between">
          <p className="flex items-center gap-1.5 text-sm font-medium"><Inbox className="size-4 text-fig" /> New enquiry</p>
          <ExampleTag />
        </div>
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">"Do you still have a spot on Saturday morning?"</p>
        <p className="mt-1 text-xs text-muted-foreground">From your website chat</p>
      </Card>
    </div>
  )
}

function Card({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div className={`rounded-2xl border bg-card/95 p-4 shadow-[0_1px_2px_rgb(14_77_60/0.05),0_18px_40px_-18px_rgb(14_77_60/0.35)] backdrop-blur ${className ?? ''}`}>
      {children}
    </div>
  )
}

const ExampleTag = () => (
  <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] font-semibold tracking-wide text-muted-foreground uppercase">Example</span>
)

// A simple fig, in Sadaf's fig and leaf colours. A stand-in until the real logo arrives.
export function FigShape({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 140" className={className}>
      <path d="M62 30c18-24 42-20 48-18-6 16-22 30-48 18z" fill="var(--figgo-leaf)" />
      <path d="M60 32c-4-8-10-12-16-13" stroke="var(--figgo-green)" strokeWidth="3" fill="none" strokeLinecap="round" />
      <path d="M60 34c-26 6-46 34-46 62 0 26 20 40 46 40s46-14 46-40c0-28-20-56-46-62z" fill="var(--figgo-fig)" />
      <path d="M60 58c-16 4-28 22-28 40 0 16 12 26 28 26s28-10 28-26c0-18-12-36-28-40z" fill="#f4c7d4" />
      <g fill="var(--figgo-fig)" opacity="0.55">
        <circle cx="52" cy="86" r="2.2" /><circle cx="64" cy="80" r="2.2" /><circle cx="70" cy="94" r="2.2" />
        <circle cx="56" cy="102" r="2.2" /><circle cx="66" cy="108" r="2.2" /><circle cx="48" cy="96" r="2.2" />
        <circle cx="74" cy="104" r="2.2" /><circle cx="60" cy="92" r="2.2" />
      </g>
    </svg>
  )
}
