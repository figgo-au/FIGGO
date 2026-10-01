import { cn } from '@/lib/utils'

// Drawn stand-ins for a post's photo: flat SVG scenes, so the marketing site has rich
// imagery with no stock licence, no image downloads and nothing to go blurry. Each is a
// few hundred bytes.

export type Scene = 'cafe' | 'home' | 'trades' | 'beauty' | 'fitness'

const SKY: Record<Scene, [string, string]> = {
  cafe: ['oklch(0.82 0.08 70)', 'oklch(0.60 0.10 45)'],
  home: ['oklch(0.86 0.06 230)', 'oklch(0.70 0.10 250)'],
  trades: ['oklch(0.84 0.09 85)', 'oklch(0.66 0.13 55)'],
  beauty: ['oklch(0.88 0.06 350)', 'oklch(0.72 0.10 10)'],
  fitness: ['oklch(0.84 0.08 170)', 'oklch(0.58 0.11 190)'],
}

function Shapes({ scene }: { scene: Scene }) {
  switch (scene) {
    case 'cafe':
      return (<>
        <circle cx="150" cy="58" r="22" fill="oklch(0.95 0.06 90)" opacity=".85" />
        <rect x="0" y="140" width="200" height="60" fill="oklch(0.38 0.06 50)" />
        <path d="M62 104h62v30a24 24 0 0 1-24 24h-14a24 24 0 0 1-24-24z" fill="oklch(0.97 0.01 80)" />
        <path d="M124 112h8a10 10 0 0 1 0 20h-8" fill="none" stroke="oklch(0.97 0.01 80)" strokeWidth="6" />
        <path d="M80 92c0-8 8-8 8-16M96 92c0-8 8-8 8-16" stroke="oklch(0.97 0.01 80)" strokeWidth="3" fill="none" strokeLinecap="round" opacity=".7" />
      </>)
    case 'home':
      return (<>
        <circle cx="48" cy="46" r="16" fill="oklch(0.97 0.04 95)" />
        <path d="M0 160c40-18 70-20 110-8s60 10 90-2v50H0z" fill="oklch(0.62 0.10 145)" />
        <path d="M70 150V104l40-30 40 30v46z" fill="oklch(0.97 0.01 80)" />
        <path d="M62 108l48-38 48 38" fill="none" stroke="oklch(0.45 0.08 30)" strokeWidth="8" strokeLinejoin="round" />
        <rect x="100" y="120" width="20" height="30" rx="2" fill="oklch(0.45 0.08 30)" />
        <rect x="78" y="112" width="14" height="14" rx="2" fill="oklch(0.80 0.08 230)" />
        <rect x="128" y="112" width="14" height="14" rx="2" fill="oklch(0.80 0.08 230)" />
      </>)
    case 'trades':
      return (<>
        <rect x="0" y="150" width="200" height="50" fill="oklch(0.42 0.05 60)" />
        <rect x="40" y="70" width="18" height="80" fill="oklch(0.30 0.03 260)" />
        <rect x="40" y="62" width="120" height="12" rx="3" fill="oklch(0.30 0.03 260)" />
        <path d="M150 74v30" stroke="oklch(0.30 0.03 260)" strokeWidth="3" />
        <rect x="138" y="104" width="24" height="20" rx="3" fill="oklch(0.75 0.15 70)" />
        <rect x="80" y="118" width="60" height="32" rx="3" fill="oklch(0.97 0.01 80)" opacity=".9" />
      </>)
    case 'beauty':
      return (<>
        <circle cx="100" cy="90" r="54" fill="oklch(0.95 0.03 350)" opacity=".6" />
        <rect x="70" y="80" width="26" height="70" rx="8" fill="oklch(0.97 0.01 80)" />
        <rect x="76" y="68" width="14" height="14" rx="3" fill="oklch(0.55 0.10 10)" />
        <rect x="104" y="100" width="32" height="50" rx="10" fill="oklch(0.80 0.08 20)" />
        <rect x="0" y="150" width="200" height="50" fill="oklch(0.62 0.08 10)" />
      </>)
    case 'fitness':
      return (<>
        <circle cx="152" cy="50" r="18" fill="oklch(0.97 0.04 95)" />
        <path d="M0 150c50-30 90-30 200-10v60H0z" fill="oklch(0.42 0.08 190)" />
        <rect x="50" y="118" width="100" height="8" rx="4" fill="oklch(0.25 0.02 260)" />
        <rect x="40" y="104" width="14" height="36" rx="4" fill="oklch(0.25 0.02 260)" />
        <rect x="146" y="104" width="14" height="36" rx="4" fill="oklch(0.25 0.02 260)" />
      </>)
  }
}

/** A square post image: scene + optional headline overlay, like the real creative. */
export function PostArt({ scene, headline, kicker, className }:
  { scene: Scene; headline?: string; kicker?: string; className?: string }) {
  const [a, b] = SKY[scene]
  const id = `sky-${scene}`
  return (
    <div className={cn('relative aspect-square overflow-hidden', className)}>
      <svg viewBox="0 0 200 200" className="absolute inset-0 size-full" preserveAspectRatio="xMidYMid slice" aria-hidden>
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={a} /><stop offset="1" stopColor={b} />
          </linearGradient>
        </defs>
        <rect width="200" height="200" fill={`url(#${id})`} />
        <Shapes scene={scene} />
      </svg>
      {headline && (
        <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/60 via-black/25 to-transparent p-[8%] pt-[30%]">
          {kicker && <p className="text-[0.6em] font-semibold uppercase tracking-wider text-white/80">{kicker}</p>}
          <p className="mt-1 text-[1em] font-semibold leading-tight text-white">{headline}</p>
        </div>
      )}
    </div>
  )
}
