import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Languages, Loader2, RefreshCw } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { errorMessage, useCrmSettings } from '@/lib/crm/api'
import type { Post } from '@/lib/types'
import { cn } from '@/lib/utils'

// The post in the business's other languages. Translated after the English is approved by
// the rules, with every number checked; the owner reads it back in English, then chooses
// to post in English, in the other language, or both.

const NAMES: Record<string, string> = { hi: 'Hindi', pa: 'Punjabi', ur: 'Urdu', te: 'Telugu', ta: 'Tamil', si: 'Sinhala', bn: 'Bengali' }
interface Translation { instagram_caption: string; facebook_post: string; back_translation: string }
type Spec = { translations?: Record<string, Translation>; publish_language?: string }

export function PostLanguages({ post, editable }: { post: Post; editable: boolean }) {
  const conf = useCrmSettings()
  const qc = useQueryClient()
  const spec = (post.creative ?? {}) as Spec
  const translations = spec.translations ?? {}
  const langs = Array.from(new Set([...(conf.data?.languages.content ?? []).filter(l => l !== 'en'), ...Object.keys(translations)]))
  const [lang, setLang] = useState<string | null>(null)
  const active = lang ?? langs[0]
  const refresh = () => qc.invalidateQueries({ predicate: q => ['campaigns'].includes(q.queryKey[0] as string) })
  const translate = useMutation({ mutationFn: (l: string) => api(`/api/posts/${post.id}/translate`, { method: 'POST', json: { language: l } }),
    onSuccess: () => { void refresh(); toast.success('Translated. Read it back below before choosing it.') }, onError: e => toast.error(errorMessage(e)) })
  const choose = useMutation({ mutationFn: (c: string) => api(`/api/posts/${post.id}/language`, { method: 'PUT', json: { publish_language: c } }),
    onSuccess: () => void refresh(), onError: e => toast.error(errorMessage(e)) })
  if (!langs.length) return null
  const choice = spec.publish_language ?? 'en'
  const tr = active ? translations[active] : undefined

  return (
    <section className="rounded-lg border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 text-sm font-medium"><Languages className="size-4 text-brand" />Languages</p>
        {langs.length > 1 && (
          <div className="inline-flex rounded-lg bg-muted p-0.5">
            {langs.map(l => <button key={l} onClick={() => setLang(l)} className={cn('rounded-md px-2.5 py-0.5 text-xs', active === l ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground')}>{NAMES[l] ?? l}</button>)}
          </div>
        )}
      </div>
      {active && !tr && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-muted-foreground">Post this in {NAMES[active] ?? active} as well. Numbers, dates and names are kept exactly.</p>
          {editable && <Button size="sm" variant="outline" onClick={() => translate.mutate(active)} disabled={translate.isPending}>
            {translate.isPending ? <Loader2 className="animate-spin" /> : <Languages />}Translate into {NAMES[active] ?? active}</Button>}
        </div>
      )}
      {active && tr && (
        <div className="mt-2 space-y-2">
          <p className="whitespace-pre-wrap rounded-md bg-subtle px-3 py-2 text-sm leading-relaxed">{tr.instagram_caption || tr.facebook_post}</p>
          <details className="text-xs">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">What it says in English</summary>
            <p className="mt-1 whitespace-pre-wrap rounded-md border px-3 py-2 leading-relaxed">{tr.back_translation}</p>
          </details>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-muted-foreground">Post in</span>
            <div role="radiogroup" aria-label="Post in" className="inline-flex rounded-lg bg-muted p-0.5">
              {([['en', 'English'], [active, NAMES[active] ?? active], [`bilingual:${active}`, 'Both']] as [string, string][]).map(([v, label]) => (
                <button key={v} role="radio" aria-checked={choice === v} disabled={!editable || choose.isPending} onClick={() => choose.mutate(v)}
                  className={cn('rounded-md px-2.5 py-1 text-xs transition-all', choice === v ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>{label}</button>
              ))}
            </div>
            {editable && <Button size="xs" variant="ghost" onClick={() => translate.mutate(active)} disabled={translate.isPending} className="ml-auto">
              {translate.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />}Redo</Button>}
          </div>
        </div>
      )}
    </section>
  )
}
