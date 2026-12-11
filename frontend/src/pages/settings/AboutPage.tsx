import { useState } from 'react'
import { AboutForm } from '@/components/about/AboutForm'
import { Notice, PageHeader, Panel } from '@/components/app/page'
import { useBusiness } from '@/components/app/useBusiness'
import { CircleCheck } from 'lucide-react'

// About your business (/settings/about, 11 Dec 2026): the logo and details FIGGO uses when
// it plans campaigns and writes posts. Also asked straight after set-up (SetupPage, step 2).

export function AboutPage() {
  const business = useBusiness()
  const [saved, setSaved] = useState(false)
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader eyebrow="Settings" title="About your business"
        description={`What FIGGO knows about ${business.name} when it plans your campaigns and writes your posts. Fill in what you like; every part is optional.`} />
      {saved && <Notice tone="info" icon={CircleCheck} className="mb-6">Saved. Your next campaign will use it.</Notice>}
      <Panel>
        <AboutForm submitLabel="Save changes" onSaved={() => { setSaved(true); window.scrollTo({ top: 0 }) }} />
      </Panel>
    </div>
  )
}
