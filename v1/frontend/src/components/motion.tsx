import { useEffect, useRef, useState, type ElementType, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

// Small, dependency-free motion pieces. Each one does its work with CSS transitions or a
// short requestAnimationFrame burst, and does nothing at all under "reduce motion".

export const reducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** Calls back once, the first time the element scrolls into view. */
export function useInView<T extends Element>(margin = '0px 0px -10% 0px') {
  const ref = useRef<T>(null)
  const [inView, setInView] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (!('IntersectionObserver' in window)) { setInView(true); return }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { setInView(true); io.disconnect() }
    }, { rootMargin: margin })
    io.observe(el)
    return () => io.disconnect()
  }, [margin])
  return [ref, inView] as const
}

/** Fades and lifts its children in as they scroll into view. */
export function Reveal({ as: Tag = 'div', delay = 0, className, children, ...rest }:
  { as?: ElementType; delay?: number; className?: string; children: ReactNode } & Record<string, unknown>) {
  const [ref, inView] = useInView<HTMLElement>()
  return (
    <Tag ref={ref} className={cn('reveal', inView && 'is-in', className)}
      style={{ '--reveal-delay': `${delay}ms` } as React.CSSProperties} {...rest}>
      {children}
    </Tag>
  )
}

/** Counts a number up from zero when it first becomes visible. */
export function CountUp({ value, suffix = '', prefix = '', duration = 1200, className }:
  { value: number; suffix?: string; prefix?: string; duration?: number; className?: string }) {
  const [ref, inView] = useInView<HTMLSpanElement>()
  const [shown, setShown] = useState(0)
  useEffect(() => {
    if (!inView) return
    if (reducedMotion()) { setShown(value); return }
    let raf = 0
    const t0 = performance.now()
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / duration)
      setShown(Math.round(value * (1 - Math.pow(1 - k, 3))))   // ease-out cubic
      if (k < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [inView, value, duration])
  return <span ref={ref} className={cn('tabular-nums', className)}>{prefix}{shown}{suffix}</span>
}

/** Cycles 0..n-1 on an interval while on screen; frozen at 0 under reduce motion. */
export function useCycle(n: number, ms: number) {
  const [ref, inView] = useInView<HTMLDivElement>('0px')
  const [i, setI] = useState(0)
  useEffect(() => {
    if (!inView || reducedMotion()) return
    const id = window.setInterval(() => setI(x => (x + 1) % n), ms)
    return () => window.clearInterval(id)
  }, [inView, n, ms])
  return [ref, i] as const
}
