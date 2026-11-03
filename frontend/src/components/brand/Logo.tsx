import { brand } from '@/config/brand'
import { cn } from '@/lib/utils'

// The one place the product's mark is drawn. Swap brand.logoSrc and this follows, at both
// sizes. Its colours come from the theme around it, so it suits Sadaf's theme too.
export function Logo({ className, onDark = false, size = 'default' }:
  { className?: string; onDark?: boolean; size?: 'default' | 'large' }) {
  const large = size === 'large'
  if (brand.logoSrc) {
    return <img src={brand.logoSrc} alt={brand.name} className={cn(large ? 'h-10 w-auto' : 'h-7 w-auto', className)} />
  }
  return (
    <span className={cn('inline-flex items-center gap-2 font-semibold tracking-tight', className)}>
      <svg viewBox="0 0 24 24" className={cn('shrink-0', large ? 'size-8' : 'size-6')} aria-hidden="true">
        <rect width="24" height="24" rx="6" className={onDark ? 'fill-night-ink' : 'fill-foreground'} />
        <path d="M5 14.5c2.2 0 2.2-3 4.5-3s2.3 3 4.5 3 2.3-3 4.5-3"
          fill="none" strokeWidth="2.2" strokeLinecap="round"
          className={onDark ? 'stroke-night' : 'stroke-background'} />
      </svg>
      <span className={large ? 'text-2xl' : 'text-[15px]'}>{brand.name}</span>
    </span>
  )
}
