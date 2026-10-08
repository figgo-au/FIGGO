import type { SVGProps } from 'react'

// Lucide 1.x dropped brand logos. These are simple line glyphs drawn in the same style
// (24px grid, 2px round strokes, currentColor) so they sit beside Lucide icons naturally.

type P = SVGProps<SVGSVGElement>
const base = { xmlns: 'http://www.w3.org/2000/svg', viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round' } as const

export function InstagramIcon(props: P) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="3" width="18" height="18" rx="5" />
      <circle cx="12" cy="12" r="4" />
      <path d="M17.5 6.5h.01" />
    </svg>
  )
}

export function FacebookIcon(props: P) {
  return (
    <svg {...base} {...props}>
      <path d="M15 3h-2a4 4 0 0 0-4 4v3H7v4h2v7h4v-7h3l1-4h-4V7a1 1 0 0 1 1-1h2z" />
    </svg>
  )
}

export function WhatsAppIcon(props: P) {
  return (
    <svg {...base} {...props}>
      <path d="M3.5 20.5l1.3-4.2A8.5 8.5 0 1 1 8 19.4z" />
      <path d="M9 8.6c0 3.4 2.9 6.4 6.4 6.4l1-1.6-2.2-1.1-1 .9a5 5 0 0 1-2.4-2.4l.9-1-1.1-2.2z" />
    </svg>
  )
}

export function GoogleIcon(props: P) {
  return (
    <svg {...base} {...props}>
      <path d="M20.5 12.2c0-.6-.1-1.2-.2-1.7H12v3.3h4.8a4.4 4.4 0 0 1-1.8 2.7" />
      <path d="M15 16.5A5.5 5.5 0 1 1 15.6 7.9" />
    </svg>
  )
}
