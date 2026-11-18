import type { ReactNode } from 'react'
import { Check, Inbox, PenLine, Plus } from 'lucide-react'
import { FacebookMark, InstagramMark } from '@/components/landing/SocialMarks'
import { brand } from '@/config/brand'

// Floating "app preview" cards, after Sadaf's samples, on the log-in and sign-up pages
// (AuthFrame). They were beside the landing page's headline too, until the demo video took
// that place (Sadaf, 18 Nov). Decoration: the words beside them say what FIGGO does, so
// these are hidden from screen readers. They show what
// FIGGO will look like, with made-up example words and no numbers, and say "Example".
export function HeroPreview() {
  return (
    <div aria-hidden="true" className="relative mx-auto h-120 w-full max-w-md select-none">
      {/* Soft fig and leaf shapes behind the cards, and FIGGO's fig floating above them. */}
      <div className="absolute top-6 right-0 size-72 rounded-full bg-fig-soft/80 blur-2xl" />
      <div className="absolute bottom-0 left-2 size-64 rounded-full bg-leaf-soft blur-2xl" />
      <img src={brand.logo.mark.src} width={brand.logo.mark.width} height={brand.logo.mark.height} alt=""
        className="float-slow absolute -top-3 right-4 h-auto w-32" />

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
    <div className={`rounded-2xl border bg-card/95 p-4 shadow-lift backdrop-blur ${className ?? ''}`}>
      {children}
    </div>
  )
}

const ExampleTag = () => (
  <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] font-semibold tracking-wide text-muted-foreground uppercase">Example</span>
)
