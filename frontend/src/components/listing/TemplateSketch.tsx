import { useId, type ReactNode } from 'react'
import type { Sketch } from '@/lib/listingChoices'
import { cn } from '@/lib/utils'

// A small illustration of each template, shown until the team has made a real example of
// each one (lib/listingChoices.ts). Drawn, not photographed: a stand-in bottle in the scene
// the template makes, in FIGGO's colours, with sample words where the template puts words.
// Each is a picture with its own background, so it looks the same in the light and dark
// themes. Decorative: the card's name says it all.

const C = {
  green: '#0e4d3c', greenDeep: '#0a3a2d', leaf: '#78a77a', leafLight: '#a9c9a6', fig: '#8a3b6a',
  figLight: '#b0628f', blush: '#e8d5db', cream: '#faf8f4', sand: '#eadfcd', sandDark: '#d6c3a5',
  wood: '#b98c62', woodDark: '#966b45', sky: '#e4ecef', gold: '#d2a95b', white: '#ffffff', ink: '#12261f',
}

const FONT = { fontFamily: 'var(--font-display, ui-sans-serif, system-ui)', fontWeight: 700 }

// The stand-in product: a glass bottle with a cap, a label and a highlight. (x, y) is the
// top-left of the body.
function Bottle({ x, y, w, h, id, label = true, tilt = 0 }: {
  x: number; y: number; w: number; h: number; id: string; label?: boolean; tilt?: number
}) {
  const cx = x + w / 2
  return (
    <g transform={tilt ? `rotate(${tilt} ${cx} ${y + h / 2})` : undefined}>
      <rect x={x + w * 0.36} y={y - h * 0.12} width={w * 0.28} height={h * 0.14} fill={`url(#${id}-glass)`} />
      <rect x={x + w * 0.26} y={y - h * 0.3} width={w * 0.48} height={h * 0.2} rx={w * 0.06} fill={`url(#${id}-cap)`} />
      <rect x={x} y={y} width={w} height={h} rx={w * 0.18} fill={`url(#${id}-glass)`} />
      {label && <>
        <rect x={x + w * 0.14} y={y + h * 0.36} width={w * 0.72} height={h * 0.34} rx={w * 0.05} fill={C.cream} opacity={0.92} />
        <rect x={x + w * 0.26} y={y + h * 0.45} width={w * 0.48} height={h * 0.05} rx={1} fill={C.green} />
        <rect x={x + w * 0.32} y={y + h * 0.55} width={w * 0.36} height={h * 0.035} rx={1} fill={C.leaf} />
      </>}
      <rect x={x + w * 0.1} y={y + h * 0.08} width={w * 0.08} height={h * 0.6} rx={w * 0.04} fill={C.white} opacity={0.55} />
    </g>
  )
}

function Leaf({ x, y, r = 0, s = 1, fill = C.leaf }: { x: number; y: number; r?: number; s?: number; fill?: string }) {
  return (
    <g transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`}>
      <path d="M0 0 C6 -10 18 -12 26 -4 C18 4 6 6 0 0Z" fill={fill} />
      <path d="M1 -1 L22 -4" stroke={C.greenDeep} strokeWidth={0.6} opacity={0.4} />
    </g>
  )
}

function Sparkle({ x, y, s = 1, fill = C.gold }: { x: number; y: number; s?: number; fill?: string }) {
  return <path transform={`translate(${x} ${y}) scale(${s})`} d="M0 -6 L1.6 -1.6 6 0 1.6 1.6 0 6 -1.6 1.6 -6 0 -1.6 -1.6Z" fill={fill} />
}

// The gradients every sketch uses, named after the sketch's own id so two cards never clash.
function Defs({ id, glass = [C.leafLight, C.green], cap = [C.gold, '#a8803a'] }: { id: string; glass?: string[]; cap?: string[] }) {
  return (
    <defs>
      <linearGradient id={`${id}-glass`} x1="0" x2="1" y1="0" y2="1">
        <stop offset="0" stopColor={glass[0]} /><stop offset="1" stopColor={glass[1]} />
      </linearGradient>
      <linearGradient id={`${id}-cap`} x1="0" x2="1">
        <stop offset="0" stopColor={cap[0]} /><stop offset="1" stopColor={cap[1]} />
      </linearGradient>
      <radialGradient id={`${id}-glow`}>
        <stop offset="0" stopColor={C.white} stopOpacity={0.85} /><stop offset="1" stopColor={C.white} stopOpacity={0} />
      </radialGradient>
      <linearGradient id={`${id}-wall`} x1="0" x2="0" y1="0" y2="1">
        <stop offset="0" stopColor={C.cream} /><stop offset="1" stopColor={C.sand} />
      </linearGradient>
    </defs>
  )
}

const SKETCHES: Record<Sketch, { box: string; draw: (id: string) => ReactNode }> = {
  studio: {
    box: '0 0 100 100',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={100} fill={`url(#${id}-wall)`} />
      <ellipse cx={50} cy={46} rx={34} ry={34} fill={`url(#${id}-glow)`} />
      <ellipse cx={50} cy={85} rx={22} ry={3.5} fill={C.sandDark} opacity={0.7} />
      <Bottle id={id} x={37} y={38} w={26} h={46} />
    </>,
  },
  setting: {
    box: '0 0 100 100',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={100} fill={C.sand} />
      <rect x={58} y={8} width={32} height={40} rx={2} fill={C.sky} />
      <path d="M74 8 V48 M58 28 H90" stroke={C.sand} strokeWidth={2} />
      <path d="M58 48 L90 48 L70 75 L40 75Z" fill={C.white} opacity={0.35} />
      <rect y={72} width={100} height={28} fill={C.wood} />
      <rect y={72} width={100} height={3} fill={C.woodDark} />
      <rect x={10} y={56} width={14} height={16} rx={2} fill={C.fig} opacity={0.85} />
      <Leaf x={17} y={56} r={-120} s={0.7} /><Leaf x={17} y={56} r={-60} s={0.8} fill={C.leafLight} /><Leaf x={17} y={56} r={-95} s={0.9} />
      <ellipse cx={52} cy={73} rx={14} ry={2.5} fill={C.woodDark} opacity={0.6} />
      <Bottle id={id} x={41} y={34} w={22} h={39} />
    </>,
  },
  flatlay: {
    box: '0 0 100 100',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={100} fill={C.blush} />
      <circle cx={80} cy={78} r={13} fill={C.fig} />
      <circle cx={80} cy={78} r={9} fill={C.figLight} />
      <circle cx={80} cy={78} r={3} fill={C.blush} />
      <circle cx={22} cy={80} r={10} fill={C.cream} />
      <circle cx={22} cy={80} r={7} fill={C.sand} />
      <Leaf x={8} y={20} r={20} s={1.1} /><Leaf x={14} y={30} r={50} s={0.8} fill={C.leafLight} />
      <Leaf x={70} y={14} r={150} s={0.9} />
      <Sparkle x={86} y={40} s={0.7} /><Sparkle x={36} y={14} s={0.5} />
      <Bottle id={id} x={38} y={32} w={24} h={44} tilt={-22} />
    </>,
  },
  closeup: {
    box: '0 0 100 100',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={100} fill={C.greenDeep} />
      <circle cx={14} cy={18} r={9} fill={C.leaf} opacity={0.25} />
      <circle cx={88} cy={26} r={12} fill={C.gold} opacity={0.18} />
      <circle cx={84} cy={84} r={7} fill={C.leaf} opacity={0.2} />
      <rect x={12} y={22} width={76} height={100} rx={16} fill={`url(#${id}-glass)`} />
      <rect x={20} y={30} width={7} height={60} rx={3.5} fill={C.white} opacity={0.5} />
      <rect x={30} y={46} width={50} height={30} rx={4} fill={C.cream} />
      <text x={55} y={60} textAnchor="middle" fontSize={8} fill={C.green} style={FONT}>Your</text>
      <text x={55} y={70} textAnchor="middle" fontSize={8} fill={C.green} style={FONT}>product</text>
      <path d="M30 84 Q55 80 80 84 M30 89 Q55 85 80 89" stroke={C.white} strokeWidth={0.8} opacity={0.35} fill="none" />
    </>,
  },
  hero: {
    box: '0 0 100 125',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={125} fill={C.green} />
      <ellipse cx={50} cy={78} rx={38} ry={38} fill={`url(#${id}-glow)`} opacity={0.35} />
      <text x={10} y={22} fontSize={12} fill={C.cream} style={FONT}>YOUR</text>
      <text x={10} y={35} fontSize={12} fill={C.cream} style={FONT}>PRODUCT</text>
      <rect x={10} y={40} width={30} height={2.5} rx={1} fill={C.gold} />
      <ellipse cx={50} cy={113} rx={24} ry={3.5} fill={C.greenDeep} />
      <Bottle id={id} x={33} y={58} w={34} h={54} />
      <Sparkle x={82} y={56} s={0.8} /><Sparkle x={20} y={92} s={0.5} fill={C.leafLight} />
    </>,
  },
  sale: {
    box: '0 0 100 125',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={125} fill={C.blush} />
      <circle cx={84} cy={12} r={22} fill={C.white} opacity={0.4} />
      <ellipse cx={34} cy={106} rx={20} ry={3} fill={C.fig} opacity={0.25} />
      <Bottle id={id} x={18} y={52} w={30} h={54} />
      <circle cx={71} cy={46} r={21} fill={C.fig} />
      <circle cx={71} cy={46} r={17.5} fill="none" stroke={C.blush} strokeWidth={0.8} strokeDasharray="2 2" />
      <text x={71} y={45} textAnchor="middle" fontSize={11} fill={C.white} style={FONT}>20%</text>
      <text x={71} y={55} textAnchor="middle" fontSize={7} fill={C.white} style={FONT}>OFF</text>
      <rect y={110} width={100} height={15} fill={C.green} />
      <text x={50} y={120.5} textAnchor="middle" fontSize={6.5} fill={C.cream} style={FONT}>YOUR OFFER HERE</text>
    </>,
  },
  lifestyle: {
    box: '0 0 100 125',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={125} fill={`url(#${id}-wall)`} />
      <rect x={56} y={10} width={34} height={44} rx={3} fill={C.sky} />
      <path d="M73 10 V54" stroke={C.cream} strokeWidth={2} />
      <path d="M56 54 L90 54 L72 92 L36 92Z" fill={C.white} opacity={0.45} />
      <rect x={6} y={40} width={36} height={2.5} fill={C.woodDark} />
      <rect x={10} y={30} width={6} height={10} fill={C.fig} /><rect x={17} y={33} width={5} height={7} fill={C.leaf} /><rect x={23} y={28} width={5} height={12} fill={C.sandDark} />
      <rect y={90} width={100} height={35} fill={C.wood} />
      <rect y={90} width={100} height={3} fill={C.woodDark} />
      <rect x={12} y={72} width={15} height={18} rx={2} fill={C.cream} />
      <Leaf x={19} y={72} r={-125} s={0.9} /><Leaf x={19} y={72} r={-70} s={0.9} fill={C.leafLight} /><Leaf x={19} y={72} r={-98} s={1.1} />
      <rect x={78} y={80} width={11} height={10} rx={2} fill={C.fig} opacity={0.8} />
      <ellipse cx={58} cy={91} rx={14} ry={2.5} fill={C.woodDark} opacity={0.6} />
      <Bottle id={id} x={47} y={52} w={22} h={39} />
    </>,
  },
  info: {
    box: '0 0 100 125',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={125} fill={C.cream} />
      <rect width={100} height={30} fill={C.leaf} opacity={0.25} />
      <text x={10} y={20} fontSize={8.5} fill={C.green} style={FONT}>Why you’ll love it</text>
      <ellipse cx={27} cy={108} rx={16} ry={2.5} fill={C.sandDark} />
      <Bottle id={id} x={12} y={54} w={30} h={54} />
      {[0, 1, 2].map(i => (
        <g key={i}>
          <circle cx={57} cy={56 + i * 18} r={4.5} fill={C.green} />
          <path d={`M55 ${56 + i * 18} l1.6 1.6 3 -3.2`} stroke={C.white} strokeWidth={1.2} fill="none" strokeLinecap="round" />
          <rect x={65} y={52 + i * 18} width={26} height={4} rx={2} fill={C.ink} opacity={0.55} />
          <rect x={65} y={58.5 + i * 18} width={18} height={3} rx={1.5} fill={C.ink} opacity={0.25} />
        </g>
      ))}
    </>,
  },
  new: {
    box: '0 0 100 125',
    draw: id => <>
      <Defs id={id} />
      <rect width={100} height={125} fill={C.leafLight} />
      <circle cx={50} cy={74} r={36} fill={C.cream} opacity={0.55} />
      <rect x={10} y={10} width={30} height={13} rx={6.5} fill={C.fig} />
      <text x={25} y={19.5} textAnchor="middle" fontSize={7.5} fill={C.white} style={FONT}>NEW</text>
      <Sparkle x={80} y={30} s={1.1} /><Sparkle x={88} y={46} s={0.6} /><Sparkle x={16} y={60} s={0.7} fill={C.white} />
      <ellipse cx={50} cy={104} rx={22} ry={3} fill={C.green} opacity={0.3} />
      <Bottle id={id} x={35} y={48} w={30} h={56} />
      <text x={50} y={119} textAnchor="middle" fontSize={7.5} fill={C.green} style={FONT}>Just arrived</text>
    </>,
  },
}

export function TemplateSketch({ sketch, className }: { sketch: Sketch; className?: string }) {
  const id = `sk${useId().replace(/[^a-zA-Z0-9]/g, '')}`
  const { box, draw } = SKETCHES[sketch]
  return (
    <svg viewBox={box} preserveAspectRatio="xMidYMid slice" aria-hidden="true" className={cn('size-full', className)}>
      {draw(id)}
    </svg>
  )
}
