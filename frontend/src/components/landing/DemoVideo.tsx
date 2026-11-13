import { useEffect, useRef, type RefObject } from 'react'
import { Reveal } from '@/components/landing/Reveal'
import { DEMO } from '@/content/landing'
import { captionPlacement } from '@/lib/captionPlacement'
import captions from '@/assets/landing/figgo-demo.en.vtt?url&no-inline'
import poster from '@/assets/landing/figgo-demo-poster.jpg'
import video from '@/assets/landing/figgo-demo.mp4'

// The demo video section of the landing page (Kalam, 13 Nov). The video is phone-shaped
// (9:16), so on a computer it sits beside its words and on a phone below them.
//
// - It plays only when someone presses play, with sound: no autoplay.
// - preload="none": nothing of the video is downloaded until then, only the cover picture
//   (about 60 KB), so the page stays light on a phone. The file is a 720p copy (about 7 MB)
//   of the 37 MB original.
// - Its width follows the screen's height too, so the whole video (and its controls) fits on
//   a laptop screen without scrolling.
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

export function DemoVideo() {
  const videoRef = useRef<HTMLVideoElement>(null)
  const trackRef = useRef<HTMLTrackElement>(null)
  useCaptionPlacement(videoRef, trackRef)
  return (
    <section id="demo" aria-labelledby="demo-heading" className="scroll-mt-20 pb-20 sm:pb-28">
      <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 sm:px-6 lg:grid-cols-[1fr_auto] lg:gap-16">
        <Reveal className="mx-auto max-w-xl text-center lg:mx-0 lg:text-left">
          <p className="text-xs font-semibold tracking-[0.2em] text-muted-foreground uppercase">{DEMO.eyebrow}</p>
          <h2 id="demo-heading" className="mt-3 font-display text-3xl font-bold tracking-tight text-balance sm:text-4xl">{DEMO.title}</h2>
          <p className="mt-4 text-lg leading-relaxed text-muted-foreground">{DEMO.body}</p>
        </Reveal>
        {/* On a computer the video's column is as wide as its contents (auto). Its width
            must not be a share of that column (100%): the browser would then size the column
            by the media itself, 540 px wide for the cover picture and 720 px for the video,
            and the video moved 90 px left when it started playing. So from lg up the width
            is fixed, and the column follows it. */}
        <Reveal delay={120} className="mx-auto w-[min(100%,22rem,calc((100dvh-7rem)*9/16))] lg:w-[min(22rem,calc((100dvh-7rem)*9/16))]">
          <video
            ref={videoRef}
            controls
            playsInline
            preload="none"
            poster={poster}
            aria-label={DEMO.label}
            className={`block aspect-9/16 w-full rounded-3xl border bg-black shadow-soft ${CAPTIONS}`}
          >
            <source src={video} type="video/mp4" />
            <track ref={trackRef} kind="captions" src={captions} srcLang="en" label="English" />
            <p className="p-6 text-sm text-white">{DEMO.fallback}</p>
          </video>
        </Reveal>
      </div>
    </section>
  )
}
