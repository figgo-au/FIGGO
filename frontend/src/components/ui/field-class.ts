// The look of every text box, <select> and <textarea>: white on the grey page, 6px corners
// (FIGGO Pro), with a green focus ring and a red edge when the value is wrong. text-base on
// phones so iPhones don't zoom in while typing. In its own file so input.tsx exports only a
// component (instant reloading in development needs that).
export const fieldClass =
  "w-full min-w-0 rounded-md border border-input bg-card px-3 text-base transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20 disabled:pointer-events-none disabled:cursor-not-allowed disabled:bg-muted disabled:opacity-60 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/15 sm:text-sm"
