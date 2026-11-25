import { GROUPS, GROUP_LABEL, type GroupName } from '@/lib/insights'
import { cn } from '@/lib/utils'

// All posts / Made through FIGGO / Made elsewhere. Three equal columns, so on a phone each
// label wraps inside its own button rather than one dropping to a second row.
export function GroupSwitch({ value, onChange, label }:
  { value: GroupName; onChange: (group: GroupName) => void; label: string }) {
  return (
    <div role="group" aria-label={label} className="grid grid-cols-3 gap-1 rounded-2xl bg-muted p-1 sm:rounded-full">
      {GROUPS.map(g => (
        <button key={g} type="button" aria-pressed={value === g} onClick={() => onChange(g)}
          className={cn(
            'rounded-xl px-2 py-2 text-[13px] leading-tight font-medium transition-colors sm:rounded-full sm:px-3 sm:text-sm sm:whitespace-nowrap',
            'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
            value === g ? 'bg-primary text-primary-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
          )}>
          {GROUP_LABEL[g]}
        </button>
      ))}
    </div>
  )
}
