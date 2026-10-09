import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Clapperboard, Film, Loader2, Trash2, Upload } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api } from '@/lib/api'
import { errorMessage } from '@/lib/crm/api'
import type { Post } from '@/lib/types'
import { cn } from '@/lib/utils'

// A post's video: a reel made from the business's own photos (no AI video), or a finished
// video the owner uploads. When one is ready, Instagram and Facebook get the video; Google
// keeps the picture. Reel or Story is the owner's choice.

interface VideoInfo {
  kind: 'reel' | 'upload'; status: 'rendering' | 'ready' | 'failed'; duration?: number
  publish_as: 'reel' | 'story'; error?: string | null; photos?: number
}
interface VideoResponse { video: VideoInfo | null; photos_available: number; suggested_captions: string[] }

export function PostVideoPanel({ post, editable }: { post: Post; editable: boolean }) {
  const qc = useQueryClient()
  const key = ['post-video', post.id]
  const q = useQuery({ queryKey: key, queryFn: () => api<VideoResponse>(`/api/posts/${post.id}/video`),
    refetchInterval: query => (query.state.data?.video?.status === 'rendering' ? 2000 : false) })
  const [making, setMaking] = useState(false)
  const [captions, setCaptions] = useState<string[] | null>(null)
  const file = useRef<HTMLInputElement>(null)
  const done = (v: { video: VideoInfo | null }) => { qc.setQueryData<VideoResponse>(key, old => old ? { ...old, video: v.video } : old); void qc.invalidateQueries({ queryKey: key }) }
  const fail = (e: unknown) => toast.error(errorMessage(e))
  const make = useMutation({ mutationFn: (c: string[]) => api<{ video: VideoInfo }>(`/api/posts/${post.id}/reel`, { method: 'POST', json: { captions: c } }),
    onSuccess: v => { done(v); setMaking(false); toast.success('Making your reel. It takes a few seconds.') }, onError: fail })
  const upload = useMutation({
    mutationFn: async (f: File) => {
      const body = new FormData(); body.append('file', f); body.append('publish_as', 'reel')
      const res = await fetch(`/api/posts/${post.id}/video`, { method: 'POST', body, credentials: 'same-origin' })
      const json = await res.json().catch(() => null)
      if (!res.ok) throw new Error(json?.detail ?? 'Upload failed')
      return json as { video: VideoInfo }
    },
    onSuccess: done, onError: (e: Error) => toast.error(e.message),
  })
  const setAs = useMutation({ mutationFn: (publish_as: string) => api<{ video: VideoInfo }>(`/api/posts/${post.id}/video`, { method: 'PUT', json: { publish_as } }), onSuccess: done, onError: fail })
  const remove = useMutation({ mutationFn: () => api<{ video: null }>(`/api/posts/${post.id}/video`, { method: 'DELETE' }), onSuccess: done, onError: fail })

  if (q.isPending || !q.data) return null
  const v = q.data.video
  const instagramOrFacebook = post.platforms.some(p => p === 'instagram' || p === 'facebook')
  if (!instagramOrFacebook) return null
  const stamp = `${v?.status}-${v?.duration}`

  return (
    <section className="rounded-lg border p-3">
      <div className="flex items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 text-sm font-medium"><Film className="size-4 text-brand" />Video</p>
        {v?.status === 'ready' && <span className="text-xs text-muted-foreground">{v.kind === 'reel' ? 'Made from your photos' : 'Your video'} · {Math.round(v.duration ?? 0)}s</span>}
      </div>

      {!v && !making && (
        <div className="mt-2 space-y-2">
          <p className="text-xs text-muted-foreground">Reels reach more people than single photos. Make one from your photos, or upload a finished video.</p>
          {editable && (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" disabled={!q.data.photos_available} onClick={() => { setCaptions(q.data!.suggested_captions.length ? q.data!.suggested_captions : ['']); setMaking(true) }}
                title={q.data.photos_available ? undefined : 'Add photos to the campaign or your brand kit first'}>
                <Clapperboard />Make a reel from {q.data.photos_available || 'your'} photo{q.data.photos_available === 1 ? '' : 's'}
              </Button>
              <Button size="sm" variant="outline" onClick={() => file.current?.click()} disabled={upload.isPending}>
                {upload.isPending ? <Loader2 className="animate-spin" /> : <Upload />}Upload a video
              </Button>
            </div>
          )}
        </div>
      )}

      {making && captions && (
        <div className="mt-2 space-y-2">
          <p className="text-xs text-muted-foreground">Short lines shown over each photo, in order. Leave one blank for no words on that photo.</p>
          {captions.map((c, i) => (
            <Input key={i} value={c} maxLength={90} onChange={e => setCaptions(cs => cs!.map((x, j) => j === i ? e.target.value : x))} aria-label={`Caption ${i + 1}`} className="h-8" />
          ))}
          <div className="flex justify-between">
            <Button size="xs" variant="ghost" onClick={() => setCaptions(cs => cs!.length < 6 ? [...cs!, ''] : cs)} disabled={captions.length >= 6}>Add a line</Button>
            <div className="flex gap-2">
              <Button size="sm" variant="ghost" onClick={() => setMaking(false)}>Cancel</Button>
              <Button size="sm" onClick={() => make.mutate(captions.filter(c => c.trim()))} disabled={make.isPending}>{make.isPending && <Loader2 className="animate-spin" />}Make reel</Button>
            </div>
          </div>
        </div>
      )}

      {v?.status === 'rendering' && (
        <p className="mt-2 flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />{v.kind === 'reel' ? 'Making your reel…' : 'Preparing your video…'}</p>
      )}
      {v?.status === 'failed' && (
        <div className="mt-2 flex items-center justify-between gap-2 rounded-md bg-st-failed-soft px-3 py-2 text-sm text-st-failed">
          <span>{v.error || 'That didn’t work.'}</span>
          {editable && <Button size="xs" variant="ghost" onClick={() => remove.mutate()}>Clear</Button>}
        </div>
      )}
      {v?.status === 'ready' && (
        <div className="mt-2 flex flex-col gap-3 sm:flex-row">
          <video key={stamp} src={`/media/${post.id}/video.mp4?v=${stamp}`} poster={`/media/${post.id}/video.jpg?v=${stamp}`} controls playsInline preload="metadata"
            className="aspect-[9/16] w-40 shrink-0 self-center rounded-lg bg-black object-cover sm:self-start" />
          <div className="min-w-0 flex-1 space-y-3">
            <div>
              <p className="text-xs font-medium text-muted-foreground">On Instagram, post it as</p>
              <div role="radiogroup" aria-label="Post as" className="mt-1 inline-flex rounded-lg bg-muted p-1">
                {(['reel', 'story'] as const).map(a => (
                  <button key={a} role="radio" aria-checked={v.publish_as === a} disabled={!editable} onClick={() => setAs.mutate(a)}
                    className={cn('rounded-md px-3 py-1 text-sm capitalize transition-all', v.publish_as === a ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>{a}</button>
                ))}
              </div>
              <p className="mt-1 text-xs text-muted-foreground">{v.publish_as === 'story' ? 'Stories disappear after 24 hours and don’t show a caption.' : 'Reels stay on your profile and show in the Reels tab.'}</p>
            </div>
            {editable && <Button size="sm" variant="ghost" className="text-destructive" onClick={() => { if (window.confirm('Remove this video? The post goes back to its picture.')) remove.mutate() }}><Trash2 />Remove video</Button>}
          </div>
        </div>
      )}
      <input ref={file} type="file" accept="video/mp4,video/quicktime,video/x-m4v,video/webm" className="hidden"
        onChange={e => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = '' }} />
    </section>
  )
}
