import { useEffect, useId, useRef } from 'react'
import { Check, Package } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { ReelTemplate } from '@/lib/listingChoices'
import { cn } from '@/lib/utils'

// A reel style, moving. With an example video (once the team has made them), the video;
// until then, a rough preview of the style's movement played on the owner's own photo
// (index.css, "Product reel styles"). Still until `playing`.
export function MotionPreview({ template, photo, playing, className }: {
  template: ReelTemplate; photo: string | null; playing: boolean; className?: string
}) {
  const video = useRef<HTMLVideoElement>(null)

  useEffect(() => {
    const v = video.current
    if (!v) return
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (playing && !still) {
      v.play().catch(() => { /* the browser may refuse; the poster stays */ })
    } else {
      v.pause()
      v.currentTime = 0
    }
  }, [playing])

  const moves = template.motion !== 'sweep'       // the light moves, not the photo
  return (
    <div className={cn('relative aspect-[9/16] w-full overflow-hidden rounded-xl bg-muted', playing && 'reel-playing', className)}>
      {template.video ? (
        <video ref={video} src={template.video} poster={template.poster ?? undefined}
          muted loop playsInline preload="none" className="size-full object-cover" />
      ) : photo ? (
        <img src={photo} alt="" draggable={false}
          className={cn('size-full object-cover', moves && `reel-motion reel-${template.motion}`)} />
      ) : (
        <span className="grid size-full place-items-center">
          <Package aria-hidden="true" className={cn('size-10 text-muted-foreground', moves && `reel-motion reel-${template.motion}`)} />
        </span>
      )}
      {!template.video && template.motion === 'sweep' && (
        <span aria-hidden="true" className="reel-motion reel-sweep pointer-events-none absolute inset-y-0 left-0 w-1/2" />
      )}
    </div>
  )
}

// A style, large, playing: "Use this style" chooses it. A real modal: Escape or a tap
// outside closes it, the page behind can't be reached or scrolled, and focus goes back to
// the card that opened it.
export function ReelPreviewDialog({ template, photo, chosen, onChoose, onClose }: {
  template: ReelTemplate; photo: string | null; chosen: boolean; onChoose: () => void; onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const d = dialog.current
    if (!d) return
    const opener = document.activeElement as HTMLElement | null
    if (!d.open) d.showModal()
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      // Not d.close(): removing the dialog closes it, and a close() here would fire a late
      // "close" event that shuts the next preview as it opens.
      document.body.style.overflow = overflow
      opener?.focus()
    }
  }, [])

  return (
    <dialog ref={dialog} aria-labelledby={titleId} onClose={onClose}
      onClick={e => { if (e.target === e.currentTarget) onClose() }}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[min(26rem,calc(100vw-2rem))] overflow-y-auto rounded-3xl border bg-card p-0 text-foreground shadow-lift backdrop:bg-black/50">
      <div className="p-4 sm:p-6">
        {/* As wide as fits: the 9:16 preview, the words and the buttons on a short phone screen. */}
        <div className="mx-auto w-[min(15rem,calc((100dvh-18rem)*9/16))]">
          <MotionPreview template={template} photo={photo} playing />
        </div>
        <h2 id={titleId} className="mt-5 text-lg font-semibold">{template.name}</h2>
        <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{template.blurb}</p>
        {!template.video && (
          <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
            A rough preview of the movement, on your photo. FIGGO’s AI makes your reel from your photo.
          </p>
        )}
        <div className="mt-5 flex flex-col gap-2 sm:flex-row-reverse">
          <Button type="button" size="lg" onClick={chosen ? onClose : onChoose} className="w-full sm:flex-1">
            {chosen ? <><Check aria-hidden="true" />Chosen</> : 'Use this style'}
          </Button>
          <Button type="button" size="lg" variant="ghost" onClick={onClose} className="w-full sm:flex-1">Close</Button>
        </div>
      </div>
    </dialog>
  )
}
