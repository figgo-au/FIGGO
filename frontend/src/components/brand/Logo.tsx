import { brand } from '@/config/brand'
import { cn } from '@/lib/utils'

const HEIGHT = { default: 'h-7', large: 'h-10', footer: 'h-24' } as const

// The one place the product's logo is drawn; the files and their sizes are in config/brand.
// The wordmark (fig + FIGGO) is the usual one. The footer uses the full logo, whose tagline
// is under a tenth of its height: at 96px it is about the size of small capitals, and
// smaller than that it can't be read, so no other size uses it.
export function Logo({ className, size = 'default' }:
  { className?: string; size?: keyof typeof HEIGHT }) {
  if (size === 'footer') {
    const file = brand.logo.full
    return <img src={file.src} width={file.width} height={file.height} alt={brand.name}
      className={cn(HEIGHT[size], 'w-auto max-w-full', className)} />
  }
  // Both wordmarks are in the page; the theme shows one (the other is display:none, so it
  // is neither seen nor read out). Outside the app the page is always light.
  const { wordmark, wordmarkDark } = brand.logo
  return (
    <>
      <img src={wordmark.src} width={wordmark.width} height={wordmark.height} alt={brand.name}
        className={cn(HEIGHT[size], 'w-auto max-w-full dark:hidden', className)} />
      <img src={wordmarkDark.src} width={wordmarkDark.width} height={wordmarkDark.height} alt={brand.name}
        loading="lazy" className={cn(HEIGHT[size], 'hidden w-auto max-w-full dark:block', className)} />
    </>
  )
}
