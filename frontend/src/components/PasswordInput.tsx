import { useState, type ComponentProps } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'

/** A password field with a show/hide toggle. Pass `shown`/`onShownChange` to drive two
 *  fields together (new password + confirm); otherwise it keeps its own state. */
export function PasswordInput({ shown, onShownChange, className, ...props }:
  Omit<ComponentProps<typeof Input>, 'type'> & { shown?: boolean; onShownChange?: (v: boolean) => void }) {
  const [own, setOwn] = useState(false)
  const visible = shown ?? own
  const toggle = () => (onShownChange ? onShownChange(!visible) : setOwn(v => !v))
  return (
    <div className="relative">
      <Input {...props} type={visible ? 'text' : 'password'} className={cn('pr-10', className)} />
      <button type="button" onClick={toggle} aria-label={visible ? 'Hide password' : 'Show password'} aria-pressed={visible}
        className="absolute inset-y-0 right-0 grid w-10 place-items-center rounded-r-xl text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        {visible ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
      </button>
    </div>
  )
}
