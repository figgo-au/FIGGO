import { useEffect, useRef, type RefObject } from 'react'
import { DEMO } from '@/content/landing'
import { captionPlacement } from '@/lib/captionPlacement'
import { cn } from '@/lib/utils'
import captions from '@/assets/landing/figgo-demo.en.vtt?url&no-inline'
import poster from '@/assets/landing/figgo-demo-poster.jpg'
import video from '@/assets/landing/figgo-demo.mp4'

// FIGGO's demo video (Kalam, 13 Nov), shown at the top of the landing page, beside the
// headline (Sadaf, 18 Nov; it had its own section further down before). Only the player:
// where it sits and how wide it is are the page's business (LandingPage.tsx, Hero).
//
// - It plays only when someone presses play, with sound: no autoplay.
// - preload="none": nothing of the video is downloaded until then, only the cover picture
//   (about 60 KB), so the page stays light on a phone. The file is a 720p copy (about 7 MB)
//   of the 37 MB original.
// - A line under it says it is a concept preview: it is the first thing on the page, while
//   every feature is still "Coming soon".
// - Captions of the voice-over (assets/landing/figgo-demo.en.vtt; demoCaptions.test.ts checks
//   them). Viewers turn them on with the player's captions button.

// How the captions look (::cue): a cream panel with FIGGO green lettering in the page's own
// font, like the "Concept preview" banner printed on the video, instead of the browser's
// black box. The text size comes from --caption-size, set below from the picture's height
// (0.8em until then); the outline in the panel's colour stands in for padding, which
// captions can't have, and grows with the text.
const CAPTIONS = [
  '[&::cue]:bg-(--figgo-cream) [&::cue]:text-(--figgo-green)',
  '[&::cue]:font-sans [&::cue]:font-semibold [&::cue]:text-[length:var(--caption-size,0.8em)] [&::cue]:leading-[1.3]',
  '[&::cue]:outline-[0.3em] [&::cue]:outline-solid [&::cue]:outline-(--figgo-cream)',
].join(' ')

// Keeps the captions just above the green bar printed on the video, at any size and in
// fullscreen (lib/captionPlacement.ts says why the browser alone gets fullscreen wrong). Runs
// when the player changes size (fullscreen too), when the video loads, and when captions are
// turned on (their cues only load then).
function useCaptionPlacement(videoRef: RefObject<HTMLVideoElement | null>, trackRef: RefObject<HTMLTrackElement | null>) {
  useEffect(() => {
    const v = videoRef.current
    const trackEl = trackRef.current
    if (!v || !trackEl) return
    const placedAt = new WeakMap<VTTCue, number>()      // each cue's own line from the .vtt, as a share
    const place = () => {
      const element = { width: v.clientWidth, height: v.clientHeight }
      const picture = { width: v.videoWidth, height: v.videoHeight }
      const { textPx } = captionPlacement(element, picture, 0)
      if (textPx > 0) v.style.setProperty('--caption-size', `${textPx}px`)
      for (const cue of Array.from(trackEl.track.cues ?? [])) {
        if (!(cue instanceof VTTCue)) continue
        if (!placedAt.has(cue)) placedAt.set(cue, typeof cue.line === 'number' ? cue.line / 100 : 0.88)
        const { line } = captionPlacement(element, picture, placedAt.get(cue)!)
        if (cue.line !== line) cue.line = line
      }
    }
    const resized = new ResizeObserver(place)
    resized.observe(v)
    v.addEventListener('loadedmetadata', place)
    trackEl.addEventListener('load', place)
    document.addEventListener('fullscreenchange', place)
    place()
    return () => {
      resized.disconnect()
      v.removeEventListener('loadedmetadata', place)
      trackEl.removeEventListener('load', place)
      document.removeEventListener('fullscreenchange', place)
    }
  }, [videoRef, trackRef])
}

export function DemoVideo({ className }: { className?: string }) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const trackRef = useRef<HTMLTrackElement>(null)
  useCaptionPlacement(videoRef, trackRef)
  return (
    <figure className={className}>
      <video
        ref={videoRef}
        controls
        playsInline
        preload="none"
        poster={poster}
        aria-label={DEMO.label}
        className={cn('block aspect-9/16 w-full rounded-3xl border bg-black shadow-lift', CAPTIONS)}
      >
        <source src={video} type="video/mp4" />
        <track ref={trackRef} kind="captions" src={captions} srcLang="en" label="English" />
        <p className="p-6 text-sm text-white">{DEMO.fallback}</p>
      </video>
      <figcaption className="mt-3 text-center text-sm text-balance text-muted-foreground">
        {DEMO.note}
      </figcaption>
    </figure>
  )
}
