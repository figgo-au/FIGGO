import { Bot, Languages, Loader2, Phone } from 'lucide-react'
import { PageHeader, Section } from '@/components/crm/common'
import { Skeleton } from '@/components/ui/skeleton'
import { Switch } from '@/components/ui/switch'
import { api } from '@/lib/api'
import { useCrmMeta, useCrmMutation, useCrmSettings } from '@/lib/crm/api'

// Which languages the business's customers speak. Posts can then be translated (and
// checked) into them; the AI front desk already answers every customer in the language they
// write or speak in, whatever is set here.

export function LanguagesTab() {
  const conf = useCrmSettings()
  const meta = useCrmMeta()
  const save = useCrmMutation((content: string[]) => api('/api/crm/settings', { method: 'PUT', json: { languages: { content } } }), { success: 'Saved' })
  const chosen = conf.data?.languages.content ?? ['en']
  const toggle = (id: string, on: boolean) => save.mutate(on ? [...chosen, id] : chosen.filter(x => x !== id))

  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Settings" title="Languages"
        description="Reach customers in the languages they read. English is always on." />
      {conf.isPending || !meta.data ? <Skeleton className="mt-8 h-72 rounded-xl" /> : (
        <div className="mt-8 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <Section title="Your posts" description="Each post gets a Translate button for these languages. You read it back in English before choosing it.">
            <ul className="divide-y">
              {meta.data.languages.map(l => (
                <li key={l.id} className="flex items-center justify-between py-2.5">
                  <span className="text-sm">{l.label}</span>
                  {l.id === 'en' ? <span className="text-xs text-muted-foreground">Always</span> : (
                    <Switch checked={chosen.includes(l.id)} onCheckedChange={v => toggle(l.id, v)} disabled={save.isPending} aria-label={l.label} />
                  )}
                </li>
              ))}
            </ul>
            {save.isPending && <Loader2 className="mt-2 size-4 animate-spin text-muted-foreground" />}
          </Section>
          <div className="space-y-4">
            <div className="rounded-xl border bg-card p-4 text-sm">
              <p className="flex items-center gap-2 font-medium"><Bot className="size-4 text-brand" />Messages and chat</p>
              <p className="mt-1 text-muted-foreground">The AI front desk replies in whatever language the customer writes in. Nothing to switch on.</p>
            </div>
            <div className="rounded-xl border bg-card p-4 text-sm">
              <p className="flex items-center gap-2 font-medium"><Phone className="size-4 text-brand" />Phone calls</p>
              <p className="mt-1 text-muted-foreground">Calls can be answered in English, Hindi, Punjabi, Urdu, Telugu, Tamil, Bengali or Sinhala; see Calls for what each phone line supports.</p>
            </div>
            <div className="rounded-xl border bg-card p-4 text-sm">
              <p className="flex items-center gap-2 font-medium"><Languages className="size-4 text-brand" />What stays in English</p>
              <p className="mt-1 text-muted-foreground">Hashtags and the words on the picture. Names, prices, dates and phone numbers are kept exactly in every language.</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
