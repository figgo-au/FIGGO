import { cva } from "class-variance-authority"
import { cn } from "@/lib/utils"

// The button styles, in their own file so links can look like buttons too, and so
// button.tsx exports only a component (instant reloading in development needs that).
//
// FIGGO's buttons are the landing page's pills (7 Nov): fully rounded, deep green for the
// one main action on a screen, outlined for the others. Sizes: sm 32px, default 36px, lg
// 48px; on touch screens each is taller, so a finger can hit it.
const variants = cva(
  "group/button inline-flex shrink-0 items-center justify-center gap-2 rounded-full border border-transparent bg-clip-padding text-sm font-medium whitespace-nowrap transition-colors outline-none select-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring active:not-aria-[haspopup]:translate-y-px disabled:pointer-events-none disabled:opacity-50 aria-invalid:border-destructive [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:bg-primary/90",
        outline: "border-primary/25 bg-card/70 text-primary hover:bg-card",
        secondary: "bg-secondary text-secondary-foreground hover:bg-[color-mix(in_oklch,var(--secondary),var(--foreground)_6%)]",
        ghost: "text-muted-foreground hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground",
        destructive: "bg-error-soft text-destructive hover:bg-[color-mix(in_oklch,var(--error-soft),var(--destructive)_10%)]",
        link: "rounded-sm text-primary underline-offset-4 hover:underline",
      },
      size: {
        default: "h-9 px-4 pointer-coarse:h-11",
        sm: "h-8 px-3.5 text-[13px] pointer-coarse:h-10 [&_svg:not([class*='size-'])]:size-3.5",
        lg: "h-12 px-6 text-base",
        icon: "size-9 pointer-coarse:size-11",
        "icon-sm": "size-8 pointer-coarse:size-10",
      },
    },
    // A link-style button is text, at any size: no padding, no fixed height.
    compoundVariants: [{ variant: "link", class: "h-auto px-0 pointer-coarse:h-auto" }],
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

// Run through cn (tailwind-merge) so that when two classes set the same thing, the variant
// or the caller's className wins over the base: without it, an outline button used on a
// link kept the base's transparent border, because the stylesheet happened to list it later.
export const buttonVariants = (props?: Parameters<typeof variants>[0]) => cn(variants(props))
