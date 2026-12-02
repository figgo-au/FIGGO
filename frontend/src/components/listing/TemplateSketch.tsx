import type { ReactNode } from 'react'
import type { Sketch } from '@/lib/listingChoices'
import { cn } from '@/lib/utils'

// A plain sketch of a template's layout, shown until the team has made a real example of
// each template (lib/listingChoices.ts). Grey shapes only, in theme colours: a stand-in
// product, where the words go, and the odd prop. Decorative: the card's name says it all.

const SHAPE = {
  product: 'fill-muted-foreground/35',
  cap: 'fill-muted-foreground/55',
  shadow: 'fill-muted-foreground/20',
  surface: 'fill-muted-foreground/15',
  words: 'fill-foreground/30',
  quiet: 'fill-foreground/15',
  light: 'fill-card/80',
  leaf: 'fill-leaf/55',
  fig: 'fill-fig/45',
  green: 'fill-primary/40',
}

// A stand-in product: a bottle (body, neck and cap) with its top-left corner at x, y.
function Product({ x, y, w, h }: { x: number; y: number; w: number; h: number }) {
  return (
    <g>
      <rect x={x + w * 0.3} y={y - h * 0.15} width={w * 0.4} height={h * 0.17} className={SHAPE.product} />
      <rect x={x + w * 0.22} y={y - h * 0.3} width={w * 0.56} height={h * 0.16} rx={2} className={SHAPE.cap} />
      <rect x={x} y={y} width={w} height={h} rx={w * 0.2} className={SHAPE.product} />
    </g>
  )
}

const SKETCHES: Record<Sketch, { box: string; draw: ReactNode }> = {
  studio: {
    box: '0 0 100 100',
    draw: <>
      <ellipse cx={50} cy={84} rx={20} ry={3} className={SHAPE.shadow} />
      <Product x={38} y={36} w={24} h={46} />
    </>,
  },
  setting: {
    box: '0 0 100 100',
    draw: <>
      <rect x={60} y={10} width={30} height={36} rx={3} className={SHAPE.light} />
      <rect x={0} y={72} width={100} height={28} className={SHAPE.surface} />
      <circle cx={22} cy={64} r={7} className={SHAPE.leaf} />
      <circle cx={16} cy={58} r={5} className={SHAPE.leaf} />
      <Product x={40} y={34} w={22} h={40} />
    </>,
  },
  flatlay: {
    box: '0 0 100 100',
    draw: <>
      <g transform="rotate(-18 50 50)"><Product x={38} y={30} w={24} h={48} /></g>
      <circle cx={20} cy={24} r={7} className={SHAPE.leaf} />
      <circle cx={80} cy={78} r={9} className={SHAPE.fig} />
      <rect x={72} y={14} width={13} height={13} rx={3} className={SHAPE.shadow} />
      <ellipse cx={20} cy={78} rx={9} ry={4} transform="rotate(-30 20 78)" className={SHAPE.leaf} />
    </>,
  },
  closeup: {
    box: '0 0 100 100',
    draw: <>
      <rect x={14} y={28} width={72} height={90} rx={14} className={SHAPE.product} />
      <rect x={26} y={50} width={48} height={28} rx={4} className={SHAPE.light} />
      <rect x={33} y={58} width={34} height={5} rx={2} className={SHAPE.words} />
      <rect x={38} y={67} width={24} height={4} rx={2} className={SHAPE.quiet} />
    </>,
  },
  hero: {
    box: '0 0 100 125',
    draw: <>
      <rect x={12} y={12} width={54} height={8} rx={2} className={SHAPE.words} />
      <rect x={12} y={24} width={34} height={5} rx={2} className={SHAPE.quiet} />
      <ellipse cx={50} cy={112} rx={24} ry={3} className={SHAPE.shadow} />
      <Product x={32} y={50} w={36} h={60} />
    </>,
  },
  sale: {
    box: '0 0 100 125',
    draw: <>
      <Product x={16} y={50} w={30} h={54} />
      <circle cx={70} cy={42} r={20} className={SHAPE.fig} />
      <rect x={60} y={36} width={20} height={5} rx={2} className={SHAPE.light} />
      <rect x={63} y={45} width={14} height={4} rx={2} className={SHAPE.light} />
      <rect x={10} y={110} width={80} height={8} rx={4} className={SHAPE.words} />
    </>,
  },
  lifestyle: {
    box: '0 0 100 125',
    draw: <>
      <rect x={56} y={10} width={34} height={42} rx={3} className={SHAPE.light} />
      <rect x={0} y={90} width={100} height={35} className={SHAPE.surface} />
      <rect x={14} y={72} width={14} height={18} rx={2} className={SHAPE.shadow} />
      <circle cx={21} cy={64} r={9} className={SHAPE.leaf} />
      <circle cx={14} cy={57} r={6} className={SHAPE.leaf} />
      <circle cx={28} cy={55} r={6} className={SHAPE.leaf} />
      <Product x={48} y={50} w={24} h={40} />
    </>,
  },
  info: {
    box: '0 0 100 125',
    draw: <>
      <rect x={12} y={12} width={60} height={8} rx={2} className={SHAPE.words} />
      <Product x={12} y={48} w={30} h={56} />
      {[0, 1, 2].map(i => (
        <g key={i}>
          <circle cx={56} cy={52 + i * 18} r={3} className={SHAPE.green} />
          <rect x={63} y={49 + i * 18} width={26} height={6} rx={2} className={SHAPE.quiet} />
        </g>
      ))}
    </>,
  },
  new: {
    box: '0 0 100 125',
    draw: <>
      <rect x={10} y={10} width={40} height={12} rx={6} className={SHAPE.green} />
      <path d="M78 34 l3 8 8 3 -8 3 -3 8 -3 -8 -8 -3 8 -3z" className={SHAPE.fig} />
      <ellipse cx={50} cy={104} rx={22} ry={3} className={SHAPE.shadow} />
      <Product x={34} y={46} w={32} h={56} />
      <rect x={22} y={112} width={56} height={6} rx={3} className={SHAPE.words} />
    </>,
  },
}

export function TemplateSketch({ sketch, className }: { sketch: Sketch; className?: string }) {
  const { box, draw } = SKETCHES[sketch]
  return (
    <svg viewBox={box} preserveAspectRatio="xMidYMid slice" aria-hidden="true" className={cn('size-full', className)}>
      {draw}
    </svg>
  )
}
