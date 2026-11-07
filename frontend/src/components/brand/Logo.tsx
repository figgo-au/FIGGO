import { brand } from '@/config/brand'
import { cn } from '@/lib/utils'

const HEIGHT = { default: 'h-7', large: 'h-10', footer: 'h-24' } as const

// The one place the product's logo is drawn; the files and their sizes are in config/brand.
// The wordmark (fig + FIGGO) is the usual one. The footer uses the full logo, whose tagline
// is under a tenth of its height: at 96px it is about the size of small capitals, and
// smaller than that it can't be read, so no other size uses it.
export function Logo({ className, size = 'default' }:
  { className?: string; size?: keyof typeof HEIGHT }) {
  const file = size === 'footer' ? brand.logo.full : brand.logo.wordmark
  return (
    <img src={file.src} width={file.width} height={file.height} alt={brand.name}
      className={cn(HEIGHT[size], 'w-auto max-w-full', className)} />
  )
}
