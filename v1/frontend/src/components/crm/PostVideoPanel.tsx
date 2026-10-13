import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Clapperboard, Film, ImageIcon, Loader2, Music, RefreshCw, Trash2, Upload, WandSparkles } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { api } from '@/lib/api'
import { errorMessage } from '@/lib/crm/api'
import type { Post } from '@/lib/types'
import { uploadWithProgress, VIDEO_ACCEPT, VIDEO_MAX_BYTES } from '@/lib/uploads'
import { cn } from '@/lib/utils'

// A post's video: a reel made from the business's own photos, or a finished video the owner
// uploads. When one is ready, Instagram and Facebook get the video; Google keeps the picture.
// The owner picks the photos and their order (or leaves it to the AI director), chooses
// music they have the rights to, and whether it goes out as a Reel or a Story.

interface VideoInfo {
  kind: 'reel' | 'upload'; status: 'rendering' | 'ready' | 'failed'; duration?: number
  publish_as: 'reel' | 'story'; error?: string | null; photos?: number; photo_refs?: string[]; captions?: string[]
  picked?: boolean; music?: { id: string; name: string } | null
  ai?: { wanted: boolean; ran?: boolean; reason?: string; dropped?: string[] }
  filled?: boolean; cover_at?: number | null; source?: { hdr?: boolean; has_audio?: boolean } | null
}
interface Candidate { ref: string; kind: 'photo' | 'design'; label: string; url: string }
interface Track { id: string; name: string; duration: number }
interface VideoResponse {
  video: VideoInfo | null; photos_available: number; photos: Candidate[]; default_photos: string[]
  suggested_captions: string[]; music: Track[]; max_photos: number
}
const STORY_MAX = 60

export function PostVideoPanel({ post, editable }: { post: Post; editable: boolean }) {
  const qc = useQueryClient()
  const key = ['post-video', post.id]
  const q = useQuery({ queryKey: key, queryFn: () => api<VideoResponse>(`/api/posts/${post.id}/video`),
    refetchInterval: query => (query.state.data?.video?.status === 'rendering' ? 2000 : false) })
  const [making, setMaking] = useState(false)
  const [progress, setProgress] = useState<number | null>(null)
  const [fill, setFill] = useState(true)
  const [choosingCover, setChoosingCover] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const done = (v: { video: VideoInfo | null }) => {
    qc.setQueryData<VideoResponse>(key, old => old ? { ...old, video: v.video } : old)
    void qc.invalidateQueries({ queryKey: key }); void qc.invalidateQueries({ queryKey: ['campaigns'] })
  }
  const fail = (e: unknown) => toast.error(errorMessage(e))
  const upload = useMutation({
    mutationFn: async (f: File) => {
      if (f.size > VIDEO_MAX_BYTES) throw new Error(`${f.name} is over 250 MB. Export a shorter or smaller version.`)
      const body = new FormData(); body.append('file', f); body.append('publish_as', 'reel'); body.append('fit', fill ? 'fill' : 'original')
      setProgress(0)
      return uploadWithProgress<{ video: VideoInfo }>(`/api/posts/${post.id}/video`, body, setProgress)
    },
    onSuccess: done, onError: e => toast.error(e instanceof Error ? e.message : errorMessage(e)), onSettled: () => setProgress(null),
  })
  const setAs = useMutation({ mutationFn: (publish_as: string) => api<{ video: VideoInfo }>(`/api/posts/${post.id}/video`, { method: 'PUT', json: { publish_as } }), onSuccess: done, onError: fail })
  const remove = useMutation({ mutationFn: () => api<{ video: null }>(`/api/posts/${post.id}/video`, { method: 'DELETE' }), onSuccess: done, onError: fail })

  if (q.isPending || !q.data) return null
  const v = q.data.video
  const instagramOrFacebook = post.platforms.some(p => p === 'instagram' || p === 'facebook')
  if (!instagramOrFacebook) return null
  const stamp = `${v?.status}-${v?.duration}-${v?.photo_refs?.join(',')}-${v?.cover_at ?? ''}`

  return (
    <section className="rounded-lg border p-3">
      <div className="flex items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 text-sm font-medium"><Film className="size-4 text-brand" />Video</p>
        {v?.status === 'ready' && <span className="text-xs text-muted-foreground">{v.kind === 'reel' ? (v.ai?.ran ? 'Directed by AI from your photos' : 'Made from your photos') : 'Your video'} · {Math.round(v.duration ?? 0)}s</span>}
      </div>

      {!v && !making && progress === null && (
        <div className="mt-2 space-y-2">
          <p className="text-xs text-muted-foreground">Reels reach more people than single photos. Make one from your photos, or upload a finished video.</p>
          {editable && (<>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" disabled={!q.data.photos_available} onClick={() => setMaking(true)}
                title={q.data.photos_available ? undefined : 'Add photos to the campaign or your brand kit first'}>
                <Clapperboard />Make a reel from your photos
              </Button>
              <Button size="sm" variant="outline" onClick={() => file.current?.click()} disabled={upload.isPending}>
                <Upload />Upload your finished video
              </Button>
            </div>
            <label className="flex items-center gap-2 text-xs text-muted-foreground">
              <Switch checked={fill} onCheckedChange={setFill} aria-label="Fill the phone screen" />
              Landscape or square video? Fill the phone screen with a soft blur of it instead of black bars.
            </label>
          </>)}
        </div>
      )}
      {progress !== null && (
        <div className="mt-2 space-y-1.5" role="status" aria-live="polite">
          <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />{progress < 1 ? `Uploading your video… ${Math.round(progress * 100)}%` : 'Checking your video…'}</p>
          <div className="h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-brand transition-all" style={{ width: `${Math.round(progress * 100)}%` }} /></div>
        </div>
      )}

      {making && <ReelMaker post={post} data={q.data} previous={v} onCancel={() => setMaking(false)} onStarted={r => { done(r); setMaking(false) }} />}

      {!making && v?.status === 'rendering' && (
        <p className="mt-2 flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />
          {v.kind === 'reel' ? (v.ai?.wanted ? 'The AI is directing your reel. About half a minute…' : 'Making your reel. About half a minute…') : 'Preparing your video for Instagram and Facebook. Longer or 4K videos take a minute or two…'}</p>
      )}
      {!making && v?.status === 'failed' && (
        <div className="mt-2 flex items-center justify-between gap-2 rounded-md bg-st-failed-soft px-3 py-2 text-sm text-st-failed">
          <span>{v.error || 'That didn’t work.'}</span>
          {editable && <Button size="xs" variant="ghost" onClick={() => remove.mutate()}>Clear</Button>}
        </div>
      )}
      {!making && v?.status === 'ready' && (
        <div className="mt-2 flex flex-col gap-3 sm:flex-row">
          <video key={stamp} src={`/media/${post.id}/video.mp4?v=${encodeURIComponent(stamp)}`} poster={`/media/${post.id}/video.jpg?v=${encodeURIComponent(stamp)}`} controls playsInline preload="metadata"
            className="aspect-[9/16] w-40 shrink-0 self-center rounded-lg bg-black object-cover sm:self-start" />
          <div className="min-w-0 flex-1 space-y-3">
            <div>
              <p className="text-xs font-medium text-muted-foreground">On Instagram and Facebook, post it as</p>
              <div role="radiogroup" aria-label="Post as" className="mt-1 inline-flex rounded-lg bg-muted p-1">
                {(['reel', 'story'] as const).map(a => (
                  <button key={a} role="radio" aria-checked={v.publish_as === a} disabled={!editable || (a === 'story' && (v.duration ?? 0) > STORY_MAX)} onClick={() => setAs.mutate(a)}
                    className={cn('rounded-md px-3 py-1 text-sm capitalize transition-all disabled:opacity-50', v.publish_as === a ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>{a}</button>
                ))}
              </div>
              <p className="mt-1 text-xs text-muted-foreground">{v.publish_as === 'story' ? 'Stories disappear after 24 hours and don’t show a caption.'
                : (v.duration ?? 0) > STORY_MAX ? `Reels stay on your profile. Over ${STORY_MAX} seconds, so it can’t be a Story.` : 'Reels stay on your profile and show in the Reels tab.'}</p>
            </div>
            {v.kind === 'reel' && (
              <p className="text-xs text-muted-foreground">{v.photos} photo{v.photos === 1 ? '' : 's'}{v.music ? ` · music: ${v.music.name}` : ' · no music'}
                {v.ai?.wanted && v.ai.ran === false && <span className="block">Made without the AI director this time ({v.ai.reason}).</span>}</p>
            )}
            {v.kind === 'upload' && (
              <p className="text-xs text-muted-foreground">Posted as you made it{v.filled ? ', on a tall frame over a blur of itself' : ''}
                {v.source?.hdr ? '. HDR colours adjusted for the feed' : ''}{v.source && v.source.has_audio === false ? '. No sound' : ''}.</p>
            )}
            {choosingCover && <CoverPicker postId={post.id} current={v.cover_at ?? null} onPicked={r => { done(r); setChoosingCover(false) }} />}
            {editable && (
              <div className="flex flex-wrap gap-2">
                {v.kind === 'reel' && <Button size="sm" variant="outline" onClick={() => setMaking(true)}><RefreshCw />Remake</Button>}
                {!choosingCover && <Button size="sm" variant="outline" onClick={() => setChoosingCover(true)}><ImageIcon />Choose cover</Button>}
                <Button size="sm" variant="ghost" className="text-destructive" onClick={() => { if (window.confirm('Remove this video? The post goes back to its picture.')) remove.mutate() }}><Trash2 />Remove video</Button>
              </div>
            )}
          </div>
        </div>
      )}
      <input ref={file} type="file" accept={VIDEO_ACCEPT} className="hidden"
        onChange={e => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = '' }} />
    </section>
  )
}

/** Frames from across the video; the one tapped becomes the cover (Instagram's thumbnail and
 *  what the Reels grid shows). */
function CoverPicker({ postId, current, onPicked }: { postId: string; current: number | null; onPicked: (v: { video: VideoInfo }) => void }) {
  const frames = useQuery({ queryKey: ['video-covers', postId], queryFn: () => api<{ covers: { at: number; url: string }[] }>(`/api/posts/${postId}/video/covers`) })
  const pick = useMutation({ mutationFn: (at: number) => api<{ video: VideoInfo }>(`/api/posts/${postId}/video/cover`, { method: 'PUT', json: { at } }),
    onSuccess: r => { onPicked(r); toast.success('Cover set.') }, onError: e => toast.error(errorMessage(e)) })
  if (frames.isPending) return <p className="flex items-center gap-2 text-xs text-muted-foreground"><Loader2 className="size-3.5 animate-spin" />Getting frames…</p>
  return (
    <div>
      <p className="text-xs font-medium text-muted-foreground">Tap a frame to use it as the cover</p>
      <div className="mt-1 grid grid-cols-6 gap-1">
        {(frames.data?.covers ?? []).map(c => (
          <button key={c.at} type="button" onClick={() => pick.mutate(c.at)} disabled={pick.isPending} aria-label={`Cover at ${c.at.toFixed(1)} seconds`}
            className={cn('overflow-hidden rounded border-2', current !== null && Math.abs(current - c.at) < 0.05 ? 'border-brand' : 'border-transparent hover:border-muted-foreground/40')}>
            <img src={c.url} alt="" className="aspect-[9/16] w-full object-cover" loading="lazy" />
          </button>
        ))}
      </div>
    </div>
  )
}

/** Choosing the photos, their order, the AI, the words, the music and Reel or Story. */
function ReelMaker({ post, data, previous, onCancel, onStarted }: {
  post: Post; data: VideoResponse; previous: VideoInfo | null; onCancel: () => void; onStarted: (v: { video: VideoInfo }) => void
}) {
  const known = new Set(data.photos.map(p => p.ref))
  const startPicks = (previous?.picked && previous.photo_refs?.filter(r => known.has(r))) || data.default_photos
  const [picks, setPicks] = useState<string[]>(startPicks)
  const [touched, setTouched] = useState(Boolean(previous?.picked))
  const [ai, setAi] = useState(previous?.ai?.wanted ?? true)
  const [music, setMusic] = useState<string | null>(previous?.music?.id ?? null)
  const [as, setAs] = useState<'reel' | 'story'>(previous?.publish_as ?? 'reel')
  const byRef = Object.fromEntries(data.photos.map(p => [p.ref, p]))
  const suggested = data.suggested_captions
  const [captions, setCaptions] = useState<Record<string, string>>(() => {
    const out: Record<string, string> = {}
    let i = 0
    for (const r of startPicks) out[r] = byRef[r]?.kind === 'photo' ? (suggested[i++] ?? '') : ''
    return out
  })
  const make = useMutation({
    mutationFn: () => api<{ video: VideoInfo }>(`/api/posts/${post.id}/reel`, { method: 'POST', json: {
      photos: touched || !ai ? picks : null, ai, music_id: music, publish_as: as,
      captions: ai ? null : picks.map(r => captions[r] ?? ''),
    } }),
    onSuccess: v => { onStarted(v); toast.success(ai ? 'The AI is directing your reel.' : 'Making your reel.') },
    onError: e => toast.error(errorMessage(e)),
  })
  const toggle = (ref: string) => { setTouched(true); setPicks(ps => ps.includes(ref) ? ps.filter(r => r !== ref) : ps.length >= data.max_photos ? ps : [...ps, ref]) }

  return (
    <div className="mt-3 space-y-3">
      <div>
        <p className="text-xs text-muted-foreground">{ai && !touched ? 'The AI picks the best of these and the order. Tap photos to choose them yourself, in the order you tap.' : 'Tap photos in the order you want them.'}</p>
        <div className="mt-2 grid grid-cols-4 gap-1.5 sm:grid-cols-6">
          {data.photos.map(p => {
            const n = picks.indexOf(p.ref)
            const on = n >= 0 && (touched || !ai)
            return (
              <button key={p.ref} type="button" onClick={() => toggle(p.ref)} aria-pressed={on} title={p.label}
                className={cn('relative aspect-square overflow-hidden rounded-md border-2 transition-all', on ? 'border-brand' : 'border-transparent opacity-80 hover:opacity-100')}>
                <img src={p.url} alt={p.label} className="size-full object-cover" loading="lazy" />
                {on && <span className="absolute left-1 top-1 grid size-5 place-items-center rounded-full bg-brand text-[11px] font-semibold text-brand-foreground">{n + 1}</span>}
                {p.kind === 'design' && <span className="absolute inset-x-0 bottom-0 bg-black/60 px-1 py-0.5 text-[10px] text-white">Has words</span>}
              </button>
            )
          })}
        </div>
        {touched && <button type="button" className="mt-1 text-xs text-brand hover:underline" onClick={() => { setTouched(false); setPicks(data.default_photos) }}>Reset</button>}
      </div>

      <label className="flex items-start justify-between gap-3 rounded-lg bg-subtle p-3 text-sm">
        <span><span className="flex items-center gap-1.5 font-medium"><WandSparkles className="size-4 text-brand" />Let the AI direct it</span>
          <span className="mt-0.5 block text-xs text-muted-foreground">Frames each photo, moves the camera toward what matters, opens on the strongest shot and writes a few words on screen, using only what’s in this post.</span></span>
        <Switch checked={ai} onCheckedChange={setAi} aria-label="Let the AI direct it" className="mt-0.5" />
      </label>

      {!ai && picks.length > 0 && (
        <div className="space-y-1.5">
          <p className="text-xs text-muted-foreground">Words over each photo. Leave one blank for none.</p>
          {picks.map((r, i) => (
            <div key={r} className="flex items-center gap-2">
              <img src={byRef[r]?.url} alt="" className="size-8 shrink-0 rounded object-cover" />
              <Input value={captions[r] ?? ''} maxLength={90} onChange={e => setCaptions(c => ({ ...c, [r]: e.target.value }))}
                aria-label={`Words on photo ${i + 1}`} placeholder={byRef[r]?.kind === 'design' ? 'Already has words' : ''} className="h-8 text-base sm:text-sm" />
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-3">
        <MusicPicker value={music} onChange={setMusic} />
        <div role="radiogroup" aria-label="Post as" className="inline-flex rounded-lg bg-muted p-1">
          {(['reel', 'story'] as const).map(a => (
            <button key={a} type="button" role="radio" aria-checked={as === a} onClick={() => setAs(a)}
              className={cn('rounded-md px-3 py-1 text-sm capitalize transition-all', as === a ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>{a}</button>
          ))}
        </div>
      </div>

      <div className="flex justify-end gap-2">
        <Button size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>
        <Button size="sm" onClick={() => make.mutate()} disabled={make.isPending || ((touched || !ai) && !picks.length)}>
          {make.isPending ? <Loader2 className="animate-spin" /> : <Check />}{previous ? 'Remake reel' : 'Make reel'}
        </Button>
      </div>
    </div>
  )
}

/** The business's own music (never a track we don't hold rights to): pick one, or add one. */
export function MusicPicker({ value, onChange }: { value: string | null; onChange: (id: string | null) => void }) {
  const qc = useQueryClient()
  const tracks = useQuery({ queryKey: ['music'], queryFn: () => api<{ tracks: Track[]; rights_text: string }>('/api/music') })
  const input = useRef<HTMLInputElement>(null)
  const add = useMutation({
    mutationFn: (f: File) => { const body = new FormData(); body.append('file', f); body.append('rights', 'true'); return api<Track>('/api/music', { method: 'POST', body }) },
    onSuccess: t => { void qc.invalidateQueries({ queryKey: ['music'] }); onChange(t.id); toast.success(`Added ${t.name}.`) },
    onError: e => toast.error(errorMessage(e)),
  })
  return (
    <div className="grid gap-1 text-xs text-muted-foreground">
      <span className="flex items-center gap-1"><Music className="size-3.5" />Music</span>
      <div className="flex gap-2">
        <select value={value ?? ''} onChange={e => e.target.value === '__add' ? input.current?.click() : onChange(e.target.value || null)}
          className="h-8 rounded-md border bg-background px-2 text-base text-foreground sm:text-sm" aria-label="Music">
          <option value="">No music</option>
          {(tracks.data?.tracks ?? []).map(t => <option key={t.id} value={t.id}>{t.name} ({Math.round(t.duration)}s)</option>)}
          <option value="__add">Add your own…</option>
        </select>
        {add.isPending && <Loader2 className="size-4 animate-spin self-center" />}
      </div>
      <input ref={input} type="file" accept="audio/mpeg,audio/mp4,audio/x-m4a,audio/aac,audio/wav,.mp3,.m4a,.aac,.wav" className="hidden"
        onChange={e => {
          const f = e.target.files?.[0]; e.target.value = ''
          if (f && window.confirm(tracks.data?.rights_text ?? 'I own this music or have a licence to use it.')) add.mutate(f)
        }} />
    </div>
  )
}
