import { brand } from '@/config/brand'
import { cn } from '@/lib/utils'

// The one place the product's mark is drawn. Swap brand.logoSrc and this follows.
export function Logo({ className, onDark = false }: { className?: string; onDark?: boolean }) {
  if (brand.logoSrc) {
    return <img src={brand.logoSrc} alt={brand.name} className={cn('h-7 w-auto', className)} />
  }
  return (
    <span className={cn('inline-flex items-center gap-2 font-semibold tracking-tight', className)}>
      <svg viewBox="0 0 24 24" className="size-6 shrink-0" aria-hidden="true">
        <rect width="24" height="24" rx="6" className={onDark ? 'fill-night-ink' : 'fill-foreground'} />
        <path d="M5 14.5c2.2 0 2.2-3 4.5-3s2.3 3 4.5 3 2.3-3 4.5-3"
          fill="none" strokeWidth="2.2" strokeLinecap="round"
          className={onDark ? 'stroke-night' : 'stroke-background'} />
      </svg>
      <span className="text-[15px]">{brand.name}</span>
    </span>
  )
}
