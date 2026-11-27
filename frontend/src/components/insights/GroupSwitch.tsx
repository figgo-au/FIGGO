import { GROUPS, GROUP_LABEL, type GroupName } from '@/lib/insights'
import { cn } from '@/lib/utils'

// All posts / Made through FIGGO / Made elsewhere. Three equal columns, so when room is
// short each label wraps inside its own button rather than one dropping to a second row.
// "Room" is the switch's own width, not the screen's (a container query, @container): on a
// laptop it sits in a half-width card, where the labels no longer fit on one line even
// though the screen is wide. They go on one line from 30rem (480px) of switch.
export function GroupSwitch({ value, onChange, label }:
  { value: GroupName; onChange: (group: GroupName) => void; label: string }) {
  return (
    <div className="@container">
      <div role="group" aria-label={label} className="grid grid-cols-3 gap-1 rounded-2xl bg-muted p-1 @[30rem]:rounded-full">
        {GROUPS.map(g => (
          <button key={g} type="button" aria-pressed={value === g} onClick={() => onChange(g)}
            className={cn(
              'min-h-10 rounded-xl px-2 py-2 text-[13px] leading-tight font-medium transition-colors @[30rem]:rounded-full @[30rem]:px-3 @[30rem]:text-sm @[30rem]:whitespace-nowrap',
              'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
              value === g ? 'bg-primary text-primary-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
            )}>
            {GROUP_LABEL[g]}
          </button>
        ))}
      </div>
    </div>
  )
}
