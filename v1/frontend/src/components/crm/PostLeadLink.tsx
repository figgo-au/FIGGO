import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Copy, ExternalLink, Link2, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { errorMessage } from '@/lib/crm/api'
import type { Post } from '@/lib/types'

// A post's enquiry page: the reel or picture plays, and an "Interested?" card asks for
// details. Share it as a story link sticker or in a DM; it also appears in the link in bio.

interface PageRow { id: string; slug: string; url: string; active: boolean; stats: { view: number; submit: number } }

export function PostLeadLink({ post }: { post: Post }) {
  const qc = useQueryClient()
  const key = ['post-capture', post.id]
  const q = useQuery({ queryKey: key, queryFn: () => api<{ page: PageRow | null }>(`/api/posts/${post.id}/capture-page`) })
  const make = useMutation({ mutationFn: () => api<PageRow>(`/api/posts/${post.id}/capture-page`, { method: 'POST' }),
    onSuccess: page => qc.setQueryData(key, { page }), onError: e => toast.error(errorMessage(e)) })
  const [copied, setCopied] = useState(false)
  if (q.isPending) return null
  const page = q.data?.page
  const copy = async (url: string) => { try { await navigator.clipboard.writeText(url); setCopied(true); setTimeout(() => setCopied(false), 1500) } catch { toast.error('Couldn’t copy') } }
  return (
    <section className="rounded-lg border p-3">
      <p className="flex items-center gap-1.5 text-sm font-medium"><Link2 className="size-4 text-brand" />Enquiry link</p>
      {!page ? (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-muted-foreground">A page for this post with an “Interested?” form. Enquiries go straight into Contacts.</p>
          <Button size="sm" variant="outline" onClick={() => make.mutate()} disabled={make.isPending}>{make.isPending && <Loader2 className="animate-spin" />}Create link</Button>
        </div>
      ) : (
        <div className="mt-2 space-y-2">
          <p className="break-all rounded-md bg-subtle px-2.5 py-1.5 font-mono text-xs">{page.url}</p>
          <div className="flex flex-wrap items-center gap-2">
            <Button size="xs" variant="outline" onClick={() => copy(page.url)}>{copied ? <Check /> : <Copy />}{copied ? 'Copied' : 'Copy'}</Button>
            <Button size="xs" variant="outline" render={<a href={page.url} target="_blank" rel="noreferrer" />} nativeButton={false}><ExternalLink />Open</Button>
            <span className="ml-auto text-xs text-muted-foreground">{page.stats.view} views · {page.stats.submit} enquiries</span>
          </div>
        </div>
      )}
    </section>
  )
}
