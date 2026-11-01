import { useId } from 'react'
import type { Platform } from '@/lib/insights'
import { cn } from '@/lib/utils'

// Small platform marks, drawn here because the icon set we use has no brand icons. Shown
// next to the platform's name, which carries the meaning, so they are hidden from screen
// readers.
export function PlatformIcon({ platform, className }: { platform: Platform; className?: string }) {
  const gradientId = useId()     // an id per icon: two icons on one page mustn't share one
  if (platform === 'facebook') {
    return (
      <svg viewBox="0 0 24 24" className={cn('size-9 shrink-0', className)} aria-hidden="true">
        <circle cx="12" cy="12" r="12" fill="#1877F2" />
        <path fill="#fff"
          d="M13.4 19.5v-6.2h2.1l.3-2.5h-2.4V9.3c0-.7.2-1.2 1.2-1.2h1.3V5.9a17 17 0 0 0-1.9-.1c-1.9 0-3.2 1.2-3.2 3.3v1.8H8.7v2.5h2.1v6.2z" />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 24 24" className={cn('size-9 shrink-0', className)} aria-hidden="true">
      <defs>
        <linearGradient id={gradientId} x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#F58529" />
          <stop offset="0.5" stopColor="#DD2A7B" />
          <stop offset="1" stopColor="#8134AF" />
        </linearGradient>
      </defs>
      <rect width="24" height="24" rx="7" fill={`url(#${gradientId})`} />
      <rect x="5.5" y="5.5" width="13" height="13" rx="4" fill="none" stroke="#fff" strokeWidth="1.8" />
      <circle cx="12" cy="12" r="3.1" fill="none" stroke="#fff" strokeWidth="1.8" />
      <circle cx="16" cy="8" r="1" fill="#fff" />
    </svg>
  )
}
