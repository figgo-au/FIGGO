import { useState } from 'react'
import { Handshake } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { Contact } from '@/lib/crm/types'
import { useBusiness } from '@/lib/queries'
import { ReferralDialog } from './ReferralDialog'

/** Real estate only: pass this contact to the sales team (or to rentals). */
export function ReferButton({ contact }: { contact: Pick<Contact, 'id' | 'name' | 'phone_display'> }) {
  const industry = useBusiness().data?.profile.industry
  const [open, setOpen] = useState(false)
  if (industry !== 'real_estate') return null
  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)}><Handshake />Refer</Button>
      <ReferralDialog open={open} onOpenChange={setOpen} contact={contact} />
    </>
  )
}
