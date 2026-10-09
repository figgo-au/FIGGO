import { LISTING_STATUS_LABEL, type ListingStatus } from '@/lib/crm/realEstate'
import { cn } from '@/lib/utils'

const STYLE: Record<ListingStatus, string> = {
  available: 'bg-st-published-soft text-st-published',
  under_offer: 'bg-st-awaiting-soft text-st-awaiting',
  draft: 'bg-muted text-muted-foreground',
  sold: 'bg-foreground text-background',
  leased: 'bg-foreground text-background',
  withdrawn: 'bg-st-expired-soft text-st-expired',
}

/** Where a listing is. Always the word, never colour alone. */
export function ListingStatusBadge({ status, className }: { status: ListingStatus; className?: string }) {
  return <span className={cn('inline-flex h-5 items-center rounded-full px-2 text-xs font-medium whitespace-nowrap', STYLE[status], className)}>{LISTING_STATUS_LABEL[status]}</span>
}
