import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { AlertCircle, Check, ExternalLink, ImagePlus, Loader2, Pencil, RefreshCw, Send, Trash2, Undo2 } from 'lucide-react'
import { CarouselStrip, PhotoRequestActions } from '@/components/creative'
import { PostLanguages } from '@/components/crm/PostLanguages'
import { PostLeadLink } from '@/components/crm/PostLeadLink'
import { PostVideoPanel } from '@/components/crm/PostVideoPanel'
import { PlatformTags, PostImage, StatusBadge } from '@/components/posts'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import {
  HASHTAGS_MAX, HASHTAGS_MIN, isEditable, localDate, localTime, PICTURE_SOURCE, PLATFORM_META, zonedToUtcIso,
} from '@/lib/posts'
import { useBusiness, usePostRequest, useReschedule } from '@/lib/queries'
import type { Platform, Post } from '@/lib/types'
import { ensureRights, pickFiles, uploadFiles } from '@/lib/uploads'
import { cn } from '@/lib/utils'

// Everything an owner can do to one post, in one card: read each platform's version,
// edit the words, move it, change the picture, approve, publish or discard.
// The server re-checks every edit against the same rules as a freshly written post
// (campaigns/rules.py), so an error here is shown verbatim: it says what to fix.

const OWN_HASHTAGS_MAX = 30   // campaigns/rules.py OWN_HASHTAGS_MAX

export function PostEditor({ post, tz, campaignTitle }: { post: Post; tz: string; campaignTitle?: string }) {
  const editable = isEditable(post)
  const live = useBusiness().data?.live ?? false
  const platforms = post.platforms.filter((p): p is Platform => p in PLATFORM_META)
  const [tab, setTab] = useState<Platform>(platforms[0] ?? 'instagram')

  return (
    <article className="overflow-hidden rounded-xl border bg-card">
      <header className="flex items-start justify-between gap-3 border-b px-4 py-3">
        <div className="min-w-0">
          {campaignTitle && <p className="truncate text-xs text-muted-foreground">{campaignTitle}{post.source === 'own' ? '' : ` · day ${post.day}`}</p>}
          <h3 className="truncate font-medium">{post.angle || 'Post'}</h3>
        </div>
        <StatusBadge status={post.status} className="shrink-0" />
      </header>

      <div className="space-y-5 p-4">
        {post.status === 'expired' && (
          <Notice tone="muted">Its time passed before anyone approved it, so it never went out. Pick a new time, or discard it.</Notice>
        )}
        {post.error && <Notice tone="error">{post.error}</Notice>}

        <When post={post} tz={tz} editable={editable} />

        {platforms.length > 1 && (
          <div role="tablist" aria-label="Platform" className="inline-flex rounded-lg bg-muted p-1">
            {platforms.map(p => (
              <button key={p} role="tab" aria-selected={tab === p} onClick={() => setTab(p)}
                className={cn('rounded-md px-3 py-1 text-sm transition-all', tab === p ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>
                {PLATFORM_META[p].label}
              </button>
            ))}
          </div>
        )}
        {platforms.includes(tab) && <Copy key={tab} post={post} platform={tab} editable={editable} />}

        <Picture post={post} editable={editable} />
        <Placement post={post} editable={editable} />
        <PostVideoPanel post={post} editable={editable} />
        <PostLeadLink post={post} />
        <PostLanguages post={post} editable={editable} />

        {post.rationale && (
          <div className="rounded-lg bg-subtle px-3 py-2.5 text-sm">
            <p className="text-xs font-medium text-muted-foreground">Why this post</p>
            <p className="mt-1 leading-relaxed">{post.rationale}</p>
          </div>
        )}

        <Results post={post} live={live} />
        <Actions post={post} live={live} />
      </div>
    </article>
  )
}

function Notice({ tone, children }: { tone: 'error' | 'muted'; children: React.ReactNode }) {
  return (
    <p role={tone === 'error' ? 'alert' : undefined} className={cn('flex gap-2 rounded-lg px-3 py-2.5 text-sm',
      tone === 'error' ? 'bg-st-failed-soft text-st-failed' : 'bg-st-expired-soft text-st-expired')}>
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />{children}
    </p>
  )
}

function When({ post, tz, editable }: { post: Post; tz: string; editable: boolean }) {
  const [date, setDate] = useState(localDate(post.scheduled_at, tz))
  const [time, setTime] = useState(localTime(post.scheduled_at, tz))
  const move = useReschedule()
  const changed = date !== localDate(post.scheduled_at, tz) || time !== localTime(post.scheduled_at, tz)
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="grid gap-1 text-xs text-muted-foreground">Date
        <Input type="date" value={date} disabled={!editable} onChange={e => setDate(e.target.value)} className="h-9 w-auto" />
      </label>
      <label className="grid gap-1 text-xs text-muted-foreground">Time
        <Input type="time" value={time} disabled={!editable} onChange={e => setTime(e.target.value)} className="h-9 w-auto" />
      </label>
      {editable && (changed || post.status === 'expired') && (
        <Button size="lg" variant="outline" disabled={move.isPending || !date || !time}
          onClick={() => move.mutate({ id: post.id, date, time, iso: zonedToUtcIso(date, time, tz) })}>
          {move.isPending && <Loader2 className="animate-spin" />}{post.status === 'expired' ? 'Reschedule' : 'Save time'}
        </Button>
      )}
    </div>
  )
}

function Copy({ post, platform, editable }: { post: Post; platform: Platform; editable: boolean }) {
  const meta = PLATFORM_META[platform]
  const original = post[meta.field] ?? ''
  const originalTags = post.hashtags.join(' ')
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(original)
  const [tags, setTags] = useState(originalTags)
  const save = usePostRequest((json: Record<string, unknown>) => ({ path: `/api/posts/${post.id}/edit`, json }), 'Saved.')

  const isIg = platform === 'instagram'
  const tagList = tags.split(/[\s,]+/).filter(Boolean).map(t => (t.startsWith('#') ? t : `#${t}`))
  const length = isIg ? `${text}\n\n${tagList.join(' ')}`.trim().length : text.length
  const over = length > meta.limit
  // The owner's own posts aren't held to our 3-5 house style: up to Instagram's own 30.
  const own = post.source === 'own'
  const badTagCount = isIg && (own ? tagList.length > OWN_HASHTAGS_MAX : tagList.length < HASHTAGS_MIN || tagList.length > HASHTAGS_MAX)

  const submit = () => {
    const json: Record<string, unknown> = {}
    if (text !== original) json[meta.field] = text
    if (isIg && tagList.join(' ') !== originalTags) json.hashtags = tagList
    if (!Object.keys(json).length) { setEditing(false); return }
    save.mutate(json, { onSuccess: () => setEditing(false) })
  }

  if (!editing) {
    return (
      <div>
        {isIg ? (
          <div className="rounded-xl border p-3">
            <p className="whitespace-pre-line text-sm leading-relaxed">{original || <span className="text-muted-foreground">Nothing written for Instagram.</span>}</p>
            {post.hashtags.length > 0 && <p className="mt-2 text-sm text-brand">{post.hashtags.join(' ')}</p>}
          </div>
        ) : (
          <p className="whitespace-pre-line rounded-xl border p-3 text-sm leading-relaxed">{original || <span className="text-muted-foreground">Nothing written for {meta.label}.</span>}</p>
        )}
        <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
          <span className="tabular-nums">{length} / {meta.limit}</span>
          {editable && <Button variant="ghost" size="sm" onClick={() => setEditing(true)}><Pencil /> Edit {meta.label}</Button>}
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-2 animate-in fade-in duration-200">
      <Textarea value={text} onChange={e => setText(e.target.value)} rows={7} aria-label={`${meta.label} text`} autoFocus />
      {isIg && (
        <Input value={tags} onChange={e => setTags(e.target.value)} placeholder="#one #two #three" aria-label="Hashtags"
          aria-invalid={badTagCount || undefined} />
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-muted-foreground">
          <span className={cn('tabular-nums', over && 'font-medium text-destructive')}>{length} / {meta.limit}</span>
          {isIg && <span className={cn(badTagCount && 'font-medium text-destructive')}> · {tagList.length} hashtags{badTagCount && (own ? `, Instagram allows up to ${OWN_HASHTAGS_MAX}` : `, Instagram needs ${HASHTAGS_MIN} to ${HASHTAGS_MAX}`)}</span>}
        </span>
        <div className="flex gap-2">
          <Button variant="ghost" size="sm" onClick={() => { setText(original); setTags(originalTags); setEditing(false) }}>Cancel</Button>
          <Button size="sm" disabled={save.isPending || over || badTagCount} onClick={submit}>
            {save.isPending && <Loader2 className="animate-spin" />}Save
          </Button>
        </div>
      </div>
    </div>
  )
}

function Picture({ post, editable }: { post: Post; editable: boolean }) {
  const c = post.creative
  const [micro, setMicro] = useState(c?.micro_label ?? '')
  const [head, setHead] = useState(post.image_headline ?? '')
  const words = usePostRequest(() => ({ path: `/api/posts/${post.id}/edit`, json: { image_headline: head, micro_label: micro } }), 'Picture updated.')
  const regen = usePostRequest(() => ({ path: `/api/posts/${post.id}/regenerate-image`, json: { brief: '' } }), 'New picture ready.')
  const wordsChanged = head !== (post.image_headline ?? '') || micro !== (c?.micro_label ?? '')

  return (
    <div className="grid gap-4 sm:grid-cols-[160px_1fr]">
      <div className="relative max-w-48 self-start overflow-hidden rounded-lg border sm:max-w-none">
        <PostImage post={post} className={cn('aspect-[4/5] w-full transition-opacity', (regen.isPending || words.isPending) && 'opacity-40')} />
        {(regen.isPending || words.isPending) && <Loader2 className="absolute inset-0 m-auto size-6 animate-spin text-foreground" aria-label="Updating picture" />}
      </div>
      <div className="min-w-0 space-y-2 text-sm">
        {c?.source && (
          <p className="flex flex-wrap items-center gap-2">
            <span className={cn('rounded-full px-2 py-0.5 text-xs font-medium',
              c.source === 'ai_generated' ? 'bg-pop-soft text-pop-ink' : c.source === 'graphic' ? 'bg-muted text-muted-foreground' : 'bg-st-published-soft text-st-published')}>
              {PICTURE_SOURCE[c.source] ?? 'Picture'}
            </span>
            {!!c.labels?.length && <span className="text-xs text-muted-foreground">shown with “{c.labels.join(' · ')}”</span>}
          </p>
        )}
        {c?.why_no_picture && c.source === 'graphic' && <p className="text-xs text-muted-foreground">{c.why_no_picture}</p>}
        {editable && c?.photo_request && c.photo_request_status === 'open' && (
          <div className="space-y-2 rounded-lg bg-st-awaiting-soft px-3 py-2.5 text-st-awaiting">
            <p className="text-sm"><span className="font-medium">The AI asks:</span> {c.photo_request}</p>
            <PhotoRequestActions post={post} />
          </div>
        )}
        {c?.photo_request_status === 'skipped' && c.if_no_photo === 'rewrite' && (
          <p className="text-xs text-muted-foreground">You skipped the photo, so the AI is reworking this post.</p>
        )}
        <CarouselStrip post={post} />
        {post.image_brief && !(c?.photo_request && c.photo_request_status === 'open') && (
          <p className="text-xs text-muted-foreground"><span className="font-medium text-foreground">Photo idea:</span> {post.image_brief}</p>
        )}
        {post.source === 'own' && <p className="text-xs text-muted-foreground">{c?.source === 'customer_video'
          ? 'A still from your video. Google gets this picture; Instagram and Facebook get the video.'
          : 'Your own photo, as you posted it. To use a different one, make a new post.'}</p>}
        {editable && post.source !== 'own' && (
          <div className="space-y-2 pt-1">
            <div className="grid gap-2">
              <Input value={micro} onChange={e => setMicro(e.target.value)} maxLength={28} placeholder="Small label" aria-label="Small label above the headline" className="h-8" />
              <Input value={head} onChange={e => setHead(e.target.value)} maxLength={56} placeholder="Headline" aria-label="Headline on the picture" className="h-8" />
            </div>
            <div className="flex flex-wrap gap-2">
              {wordsChanged && <Button size="sm" disabled={words.isPending} onClick={() => words.mutate(undefined)}><Check /> Update words</Button>}
              <Button size="sm" variant="outline" disabled={regen.isPending} onClick={() => regen.mutate(undefined)}>
                {regen.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />} New picture
              </Button>
              <AddPhotos post={post} />
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

/** Property posts (offer, proof) only ever use the campaign's own photos, so their photos
 *  are added right here. Other posts draw on the business's photos, kept on Business. */
function AddPhotos({ post }: { post: Post }) {
  const qc = useQueryClient()
  const [busy, setBusy] = useState(false)
  const family = post.creative?.family
  if (family !== 'offer' && family !== 'proof') {
    const wants = family === 'people' || family === 'local'
    return (
      <Button size="sm" variant="ghost" render={<Link to="/app/business" />} nativeButton={false}>
        <ImagePlus /> {wants ? 'Add your photos' : 'Your photos'}
      </Button>
    )
  }
  return (
    <Button size="sm" variant="ghost" disabled={busy} onClick={async () => {
      if (!(await ensureRights())) return
      const files = await pickFiles(true)
      if (!files.length) return
      setBusy(true)
      const ok = await uploadFiles(`/api/campaigns/${post.campaign_id}/photos`, files)
      if (ok) toast.success(`Added ${ok} photo${ok > 1 ? 's' : ''}. The property posts are updating.`)
      // The server re-picks pictures in the background; look again shortly after.
      await qc.invalidateQueries({ queryKey: ['campaigns'] })
      setTimeout(() => void qc.invalidateQueries({ queryKey: ['campaigns'] }), 2000)
      setBusy(false)
    }}>
      {busy ? <Loader2 className="animate-spin" /> : <ImagePlus />} {post.creative?.source === 'customer_photo' ? 'Add more photos' : 'Add property photos'}
    </Button>
  )
}

/** A picture post goes to Instagram and Facebook as a feed post or as a Story (its picture
 *  shown whole on a 9:16 frame). A post with a video makes this choice on the video. */
function Placement({ post, editable }: { post: Post; editable: boolean }) {
  const set = usePostRequest((publish_as: 'post' | 'story') => ({ path: `/api/posts/${post.id}/placement`, method: 'PUT', json: { publish_as } }),
    'Updated.')
  const social = post.platforms.some(p => p === 'instagram' || p === 'facebook')
  if (!social || post.creative?.video || !post.media_path) return null
  const story = post.creative?.publish_as === 'story'
  return (
    <div className="flex flex-col gap-3 rounded-lg border p-3 sm:flex-row sm:items-start">
      <div className="min-w-0 flex-1">
        <p className="text-xs font-medium text-muted-foreground">On Instagram and Facebook, post it as</p>
        <div role="radiogroup" aria-label="Post or Story" className="mt-1 inline-flex rounded-lg bg-muted p-1">
          {(['post', 'story'] as const).map(a => (
            <button key={a} role="radio" aria-checked={(a === 'story') === story} disabled={!editable || set.isPending} onClick={() => set.mutate(a)}
              className={cn('rounded-md px-3 py-1 text-sm capitalize transition-all', (a === 'story') === story ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>{a}</button>
          ))}
        </div>
        <p className="mt-1 text-xs text-muted-foreground">{story
          ? `A Story shows full screen for 24 hours, without the caption.${post.platforms.includes('google_business') ? ' Google still gets a normal post.' : ''}`
          : 'A post stays on your profile with its caption.'}</p>
      </div>
      {story && <img src={`/media/${post.id}/story.jpg?v=${encodeURIComponent(String(post.media_path).split(/[\\/]/).pop() ?? '')}`} alt="How the Story looks"
        className="aspect-[9/16] w-24 shrink-0 self-center rounded-md border object-cover sm:self-start" />}
    </div>
  )
}

function Results({ post, live }: { post: Post; live: boolean }) {
  const rs = Object.entries(post.results ?? {})
  if (!rs.length) return null
  return (
    <ul className="space-y-1.5 rounded-lg border p-3 text-sm">
      {rs.map(([pl, r]) => (
        <li key={pl} className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{PLATFORM_META[pl as Platform]?.label ?? pl}</span>
          <span className={r?.status === 'published' ? 'text-st-published' : r?.status === 'failed' ? 'text-st-failed' : 'text-muted-foreground'}>{r?.status}</span>
          {!live && r?.status === 'published' && <span className="rounded bg-pop-soft px-1.5 text-xs text-pop-ink">simulated, not really posted</span>}
          {r?.url && <a href={r.url} target="_blank" rel="noopener" className="inline-flex items-center gap-1 text-brand hover:underline">Open <ExternalLink className="size-3" /></a>}
          {r?.error && <span className="text-xs text-st-failed">{r.error}</span>}
        </li>
      ))}
    </ul>
  )
}

function Actions({ post, live }: { post: Post; live: boolean }) {
  const approve = usePostRequest(() => ({ path: `/api/posts/${post.id}/approve` }), 'Approved. It will go out on time.')
  const unapprove = usePostRequest(() => ({ path: `/api/posts/${post.id}/unapprove` }), 'Moved back to drafts.')
  const now = usePostRequest(() => ({ path: `/api/posts/${post.id}/publish-now` }), live ? 'Sent to publish.' : 'Simulated publish done.')
  const discard = usePostRequest(() => ({ path: `/api/posts/${post.id}/discard` }), 'Discarded.')
  const busy = approve.isPending || unapprove.isPending || now.isPending || discard.isPending
  const s = post.status

  return (
    <div className="flex flex-wrap items-center gap-2 border-t pt-4">
      {s === 'awaiting_approval' && (
        <Button disabled={busy} onClick={() => approve.mutate(undefined)} className="active:scale-95">
          {approve.isPending ? <Loader2 className="animate-spin" /> : <Check />} Approve
        </Button>
      )}
      {s === 'scheduled' && (
        <Button variant="outline" disabled={busy} onClick={() => unapprove.mutate(undefined)}>
          {unapprove.isPending ? <Loader2 className="animate-spin" /> : <Undo2 />} Undo approval
        </Button>
      )}
      <PlatformTags post={post} />
      <div className="ml-auto flex gap-2">
        {(s === 'awaiting_approval' || s === 'scheduled') && (
          <Button variant="ghost" size="sm" disabled={busy}
            onClick={() => (!live || window.confirm('Publish this post now, to the real accounts?')) && now.mutate(undefined)}>
            <Send /> {live ? 'Publish now' : 'Simulate publish'}
          </Button>
        )}
        {(s === 'awaiting_approval' || s === 'expired') && (
          <Button variant="ghost" size="sm" disabled={busy} className="text-destructive hover:bg-destructive/10 hover:text-destructive"
            onClick={() => window.confirm('Discard this post? It cannot be undone.') && discard.mutate(undefined)}>
            <Trash2 /> Discard
          </Button>
        )}
      </div>
    </div>
  )
}
