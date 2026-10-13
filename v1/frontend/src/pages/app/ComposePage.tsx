import { useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  CalendarClock, CheckCircle2, ChevronLeft, ChevronRight, ExternalLink, FileText, Film, ImagePlus, Loader2, Send, Smartphone, Sparkles, WandSparkles, X,
} from 'lucide-react'
import { toast } from 'sonner'
import { PageHeader } from '@/components/crm/common'
import { MusicPicker } from '@/components/crm/PostVideoPanel'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { api, ApiError } from '@/lib/api'
import { addDays, todayIn } from '@/lib/crm/dates'
import { dayKey, fmt, PLATFORM_META, timeOf } from '@/lib/posts'
import { useBusiness } from '@/lib/queries'
import type { Platform, Post } from '@/lib/types'
import { ACCEPT, ensureRights, pickFiles } from '@/lib/uploads'
import { cn } from '@/lib/utils'

// New post: one post the owner writes (or has the AI draft), with their own photos, sent to
// the accounts they pick as a post, a Story or a reel -- now, at a time, or saved as a draft.
// The server checks it like any other post (content/compose.py) and says what to fix.

type Format = 'post' | 'story' | 'reel'
type When = 'now' | 'schedule' | 'draft'
interface Target { platform: Platform; available: boolean; handle: string | null; via: 'yours' | 'shared' | 'test' | null }
interface Targets { live: boolean; targets: Target[] }
interface Photo { id: string; bucket: string; url: string; low_res: boolean }
interface Draft { instagram_caption: string; hashtags: string[]; facebook_post: string; google_business_post: string; image_headline: string }

const FORMATS: { id: Format; label: string; hint: string }[] = [
  { id: 'post', label: 'Post', hint: 'One photo, or up to 10 as a carousel. Stays on your profile.' },
  { id: 'story', label: 'Story', hint: 'Full screen for 24 hours. Stories show no caption, so the picture does the talking.' },
  { id: 'reel', label: 'Reel', hint: 'A short video made from your photos. Reels reach the most new people.' },
]
const MAX_PHOTOS = 10

export function ComposePage() {
  const qc = useQueryClient()
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'
  const targets = useQuery({ queryKey: ['compose-targets'], queryFn: () => api<Targets>('/api/compose/targets') })
  const [platforms, setPlatforms] = useState<Platform[] | null>(null)
  const [format, setFormat] = useState<Format>('post')
  const [photos, setPhotos] = useState<Photo[]>([])
  const [uploading, setUploading] = useState(false)
  const [note, setNote] = useState('')
  const [writing, setWriting] = useState(false)
  const [caption, setCaption] = useState('')
  const [tags, setTags] = useState('')
  const [headline, setHeadline] = useState('')
  const [perPlatform, setPerPlatform] = useState(false)
  const [fb, setFb] = useState('')
  const [google, setGoogle] = useState('')
  const [reelAi, setReelAi] = useState(true)
  const [musicId, setMusicId] = useState<string | null>(null)
  const [when, setWhen] = useState<When>('now')
  const today = todayIn(tz)
  const [date, setDate] = useState(addDays(today, 1))
  const [time, setTime] = useState('18:00')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<Post | null>(null)

  const available = useMemo(() => (targets.data?.targets ?? []).filter(t => t.available).map(t => t.platform), [targets.data])
  const chosen = platforms ?? available.filter(p => p !== 'google_business')
  const live = targets.data?.live ?? false
  const social = chosen.some(p => p === 'instagram' || p === 'facebook')
  const tagList = tags.split(/[\s,]+/).filter(Boolean).map(t => (t.startsWith('#') ? t : `#${t}`))

  const toggle = (p: Platform) => setPlatforms(chosen.includes(p) ? chosen.filter(x => x !== p) : [...chosen, p])

  async function addPhotos() {
    if (!(await ensureRights())) return
    const files = (await pickFiles(true)).slice(0, MAX_PHOTOS - photos.length)
    if (!files.length) return
    setUploading(true)
    let bucket = photos[0]?.bucket ?? ''
    for (const file of files) {
      if (!ACCEPT.split(',').includes(file.type)) { toast.error(`${file.name}: only JPG, PNG or WebP images.`); continue }
      const form = new FormData(); form.append('file', file); form.append('bucket', bucket)
      try {
        const p = await api<Photo>('/api/compose/photos', { method: 'POST', body: form })
        bucket = p.bucket
        setPhotos(ps => [...ps, p])
        if (p.low_res) toast.message(`${file.name} is small, so it may look soft once posted.`)
      } catch (e) { toast.error(`${file.name}: ${e instanceof ApiError ? e.message : 'upload failed'}`) }
    }
    setUploading(false)
  }
  const move = (i: number, d: -1 | 1) => setPhotos(ps => { const n = [...ps]; [n[i], n[i + d]] = [n[i + d], n[i]]; return n })
  const remove = (p: Photo) => { setPhotos(ps => ps.filter(x => x.id !== p.id)); void api(`/api/compose/photos/${p.bucket}/${p.id}`, { method: 'DELETE' }).catch(() => null) }

  async function writeForMe() {
    setWriting(true); setError(null)
    try {
      const d = await api<Draft>('/api/compose/write', { method: 'POST', json: { note, platforms: chosen.length ? chosen : ['instagram'], format } })
      setCaption(d.instagram_caption || d.facebook_post || d.google_business_post)
      setTags(d.hashtags.join(' '))
      if (d.image_headline && format !== 'reel') setHeadline(d.image_headline)
      const differs = (d.facebook_post && d.facebook_post !== d.instagram_caption) || (d.google_business_post && d.google_business_post !== d.instagram_caption)
      setFb(d.facebook_post); setGoogle(d.google_business_post); setPerPlatform(Boolean(differs && d.instagram_caption))
      toast.success('Drafted. Read it through and change anything you like.')
    } catch (e) { setError(e instanceof ApiError ? e.message : 'The AI couldn’t write this just now.') }
    setWriting(false)
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (when === 'now' && live) {
      const where = (targets.data?.targets ?? []).filter(t => chosen.includes(t.platform)).map(t => `${PLATFORM_META[t.platform].label}${t.handle ? ` @${t.handle}` : ''}`).join(', ')
      if (!window.confirm(`Post this now to ${where}? It goes to the real accounts.`)) return
    }
    setSending(true); setError(null)
    try {
      const post = await api<Post>('/api/compose', { method: 'POST', json: {
        platforms: chosen, format, bucket: photos[0]?.bucket ?? '', photos: photos.map(p => p.id),
        caption, hashtags: tagList, headline, facebook_post: perPlatform ? fb : '', google_business_post: perPlatform ? google : '',
        when, date, time, reel_ai: reelAi, music_id: musicId,
      } })
      void qc.invalidateQueries({ predicate: q => ['campaigns', 'stats'].includes(q.queryKey[0] as string) })
      setDone(post)
    } catch (err) { setError(err instanceof ApiError ? err.message : 'Something went wrong. Try again.') }
    setSending(false)
  }

  if (done) return <Done post={done} tz={tz} live={live} onAnother={() => {
    setDone(null); setPhotos([]); setCaption(''); setTags(''); setHeadline(''); setNote(''); setFb(''); setGoogle(''); setPerPlatform(false)
  }} />

  const needsCaption = format !== 'story'
  const canSend = chosen.length > 0 && (photos.length > 0 || headline.trim()) && (format !== 'reel' || photos.length > 0)
    && (!needsCaption || caption.trim() || (perPlatform && (fb.trim() || google.trim())))

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-8 sm:py-10">
      <PageHeader eyebrow="Marketing" title="New post"
        description="Write it once and send it to your accounts from here: a post, a Story or a reel, now or later." />
      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <form onSubmit={submit} className="space-y-7 rounded-xl border bg-card p-5 sm:p-6">
          {error && <p role="alert" className="rounded-md bg-st-failed-soft px-3 py-2 text-sm text-st-failed">{error}</p>}

          <Section title="Where">
            {targets.isPending ? <Loader2 className="size-4 animate-spin text-muted-foreground" /> : (
              <div className="flex flex-wrap gap-2">
                {(targets.data?.targets ?? []).map(t => {
                  const on = chosen.includes(t.platform)
                  return (
                    <button key={t.platform} type="button" aria-pressed={on} disabled={!t.available} onClick={() => toggle(t.platform)}
                      title={t.available ? undefined : 'Not linked yet: Settings > Connections'}
                      className={cn('flex flex-col items-start rounded-lg border px-3 py-2 text-left text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50',
                        on ? 'border-brand bg-brand-soft text-brand dark:bg-brand/20 dark:text-brand-bright' : 'text-muted-foreground hover:text-foreground')}>
                      <span className="font-medium">{PLATFORM_META[t.platform].label}</span>
                      <span className="text-xs opacity-80">{t.available ? t.handle ? `@${t.handle}` : t.via === 'test' ? 'Test mode' : 'Linked' : 'Not linked'}</span>
                    </button>
                  )
                })}
              </div>
            )}
            {!live && targets.data && <p className="text-xs text-muted-foreground">Test mode: nothing is really posted from this server.</p>}
            {live && <p className="text-xs text-muted-foreground"><Link to="/app/settings/connections" className="text-brand hover:underline">Link your own accounts</Link> to post to them instead.</p>}
          </Section>

          <Section title="Post it as">
            <div role="radiogroup" aria-label="Post it as" className="inline-flex rounded-lg bg-muted p-1">
              {FORMATS.map(f => (
                <button key={f.id} type="button" role="radio" aria-checked={format === f.id} onClick={() => setFormat(f.id)}
                  className={cn('rounded-md px-4 py-1.5 text-sm transition-all', format === f.id ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>{f.label}</button>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">{FORMATS.find(f => f.id === format)!.hint}
              {format !== 'post' && chosen.includes('google_business') && ' Google gets it as a normal post with the first photo.'}</p>
            {format !== 'post' && !social && <p className="text-xs text-st-failed">Stories and reels go to Instagram and Facebook. Pick one of those above.</p>}
          </Section>

          <Section title="Photos" aside={`${photos.length} / ${MAX_PHOTOS}`}>
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
              {photos.map((p, i) => (
                <div key={p.id} className="group relative aspect-square overflow-hidden rounded-lg border bg-muted">
                  <img src={p.url} alt={`Photo ${i + 1}`} className="size-full object-cover" />
                  <span className="absolute left-1.5 top-1.5 grid size-5 place-items-center rounded-full bg-black/60 text-[11px] font-medium text-white">{i + 1}</span>
                  <button type="button" onClick={() => remove(p)} aria-label={`Remove photo ${i + 1}`}
                    className="absolute right-1 top-1 grid size-7 place-items-center rounded-full bg-black/60 text-white hover:bg-black/80"><X className="size-3.5" /></button>
                  <div className="absolute inset-x-1 bottom-1 flex justify-between">
                    <button type="button" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move earlier"
                      className="grid size-7 place-items-center rounded-full bg-black/60 text-white disabled:invisible"><ChevronLeft className="size-4" /></button>
                    <button type="button" disabled={i === photos.length - 1} onClick={() => move(i, 1)} aria-label="Move later"
                      className="grid size-7 place-items-center rounded-full bg-black/60 text-white disabled:invisible"><ChevronRight className="size-4" /></button>
                  </div>
                </div>
              ))}
              {photos.length < MAX_PHOTOS && (
                <button type="button" onClick={addPhotos} disabled={uploading}
                  className="grid aspect-square place-items-center rounded-lg border border-dashed text-muted-foreground transition-colors hover:bg-subtle hover:text-foreground">
                  <span className="flex flex-col items-center gap-1 text-xs">{uploading ? <Loader2 className="size-5 animate-spin" /> : <ImagePlus className="size-5" />}{uploading ? 'Adding…' : 'Add photos'}</span>
                </button>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              {format === 'reel' ? 'Each photo becomes a few seconds of the reel, in this order.'
                : format === 'story' ? (photos.length > 1 ? 'Several photos make a short video Story.' : 'One photo fills the Story.')
                : photos.length > 1 ? 'Several photos make a carousel on Instagram and an album on Facebook.'
                : 'Used as it is: we only correct the lighting. No photo? Write some words for the picture and we make a branded graphic.'}
            </p>
            {(format === 'reel' || (format === 'story' && photos.length > 1)) && (
              <div className="space-y-3 rounded-lg bg-subtle p-3">
                <label className="flex items-start justify-between gap-3 text-sm">
                  <span><span className="flex items-center gap-1.5 font-medium"><WandSparkles className="size-4 text-brand" />Let the AI direct it</span>
                    <span className="mt-0.5 block text-xs text-muted-foreground">It frames each photo, moves the camera toward what matters and writes a few words on screen. Keeps your order.</span></span>
                  <Switch checked={reelAi} onCheckedChange={setReelAi} aria-label="Let the AI direct it" className="mt-0.5" />
                </label>
                <MusicPicker value={musicId} onChange={setMusicId} />
              </div>
            )}
          </Section>

          <Section title="Words">
            <div className="space-y-1.5">
              <Label htmlFor="c-note" className="text-xs text-muted-foreground">What’s it about? (for the AI)</Label>
              <div className="flex flex-col gap-2 sm:flex-row">
                <Textarea id="c-note" rows={2} value={note} onChange={e => setNote(e.target.value)} maxLength={1500}
                  placeholder="e.g. Open home this Saturday 10am, 14 Cameron St Balmain, renovated 3 bed with a new kitchen" className="text-base sm:text-sm" />
                <Button type="button" variant="outline" onClick={writeForMe} disabled={writing || note.trim().length < 3} className="shrink-0 sm:self-start">
                  {writing ? <Loader2 className="animate-spin" /> : <Sparkles />}Write it for me
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">It only uses what you write here and your business details, and never invents a price or a figure.</p>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="c-caption">Caption{!needsCaption && <span className="font-normal text-muted-foreground"> (Stories don’t show one)</span>}</Label>
              <Textarea id="c-caption" rows={5} value={caption} onChange={e => setCaption(e.target.value)} maxLength={2200} className="text-base sm:text-sm" />
              <div className="flex justify-between text-xs text-muted-foreground"><span>{tagList.length} hashtag{tagList.length === 1 ? '' : 's'}</span><span className="tabular-nums">{`${caption}\n\n${tagList.join(' ')}`.trim().length} / 2200</span></div>
              <Input value={tags} onChange={e => setTags(e.target.value)} placeholder="#BalmainRealEstate #OpenHome" aria-label="Hashtags" className="text-base sm:text-sm" />
            </div>
            {format !== 'reel' && (
              <div className="space-y-1.5">
                <Label htmlFor="c-head">Words on the picture <span className="font-normal text-muted-foreground">(optional)</span></Label>
                <Input id="c-head" value={headline} onChange={e => setHeadline(e.target.value)} maxLength={56} placeholder="e.g. Open home Saturday" className="text-base sm:text-sm" />
                <p className="text-xs text-muted-foreground">{photos.length ? 'Set over your first photo in your brand colours. Leave it empty to post the photo as it is.' : 'With no photo, these words become a branded graphic.'}</p>
              </div>
            )}
            {chosen.some(p => p !== 'instagram') && (
              <div className="space-y-2">
                <label className="flex items-center gap-2 text-sm"><Switch checked={perPlatform} onCheckedChange={v => { setPerPlatform(v); if (v) { setFb(f => f || caption); setGoogle(g => g || caption) } }} aria-label="Different words per platform" />Different words for Facebook or Google</label>
                {perPlatform && chosen.includes('facebook') && <Textarea rows={4} value={fb} onChange={e => setFb(e.target.value)} aria-label="Facebook post" placeholder="Facebook" maxLength={5000} className="text-base sm:text-sm" />}
                {perPlatform && chosen.includes('google_business') && (
                  <div><Textarea rows={3} value={google} onChange={e => setGoogle(e.target.value)} aria-label="Google Business post" placeholder="Google Business Profile" maxLength={1500} className="text-base sm:text-sm" />
                    <p className="mt-1 text-right text-xs tabular-nums text-muted-foreground">{google.length} / 1500</p></div>
                )}
              </div>
            )}
          </Section>

          <Section title="When">
            <div role="radiogroup" aria-label="When" className="inline-flex rounded-lg bg-muted p-1">
              {([['now', 'Now'], ['schedule', 'Schedule'], ['draft', 'Save as draft']] as [When, string][]).map(([id, l]) => (
                <button key={id} type="button" role="radio" aria-checked={when === id} onClick={() => setWhen(id)}
                  className={cn('rounded-md px-3 py-1.5 text-sm transition-all', when === id ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground')}>{l}</button>
              ))}
            </div>
            {when !== 'now' && (
              <div className="flex flex-wrap items-end gap-2">
                <label className="grid gap-1 text-xs text-muted-foreground">Date<Input type="date" min={today} value={date} onChange={e => setDate(e.target.value)} className="h-9 w-auto text-base sm:text-sm" /></label>
                <label className="grid gap-1 text-xs text-muted-foreground">Time<Input type="time" value={time} onChange={e => setTime(e.target.value)} className="h-9 w-auto text-base sm:text-sm" /></label>
              </div>
            )}
            <p className="text-xs text-muted-foreground">{when === 'draft' ? 'It waits in your calendar for approval, like the posts the AI writes.' : when === 'schedule' ? 'Approved now; it goes out at that time.' : format === 'post' ? 'It goes out as soon as you press the button.' : 'It goes out as soon as it’s ready.'}</p>
          </Section>

          <div className="flex items-center justify-end gap-3 border-t pt-5">
            <Button type="submit" size="lg" disabled={sending || !canSend}>
              {sending ? <Loader2 className="animate-spin" /> : when === 'now' ? <Send /> : when === 'schedule' ? <CalendarClock /> : <FileText />}
              {when === 'now' ? (live ? 'Post now' : 'Post now (test)') : when === 'schedule' ? 'Schedule' : 'Save draft'}
            </Button>
          </div>
        </form>

        <Preview format={format} photos={photos} caption={caption} tags={tagList} headline={headline} />
      </div>
    </div>
  )
}

function Section({ title, aside, children }: { title: string; aside?: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2.5">
      <div className="flex items-baseline justify-between"><h2 className="text-sm font-semibold">{title}</h2>{aside && <span className="text-xs tabular-nums text-muted-foreground">{aside}</span>}</div>
      {children}
    </section>
  )
}

/** A rough phone view: the picture at its real shape, the words under it. */
function Preview({ format, photos, caption, tags, headline }: { format: Format; photos: Photo[]; caption: string; tags: string[]; headline: string }) {
  const tall = format !== 'post'
  return (
    <aside className="hidden lg:block">
      <div className="sticky top-6 space-y-2">
        <p className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground"><Smartphone className="size-3.5" />Preview</p>
        <div className="overflow-hidden rounded-2xl border bg-card shadow-sm">
          <div className={cn('relative bg-muted', tall ? 'aspect-[9/16]' : 'aspect-[4/5]')}>
            {photos[0] ? <img src={photos[0].url} alt="" className="size-full object-cover" /> : (
              <div className="grid size-full place-items-center bg-brand p-6 text-center text-lg font-semibold text-brand-foreground">{headline || 'Your picture'}</div>
            )}
            {photos[0] && headline && format !== 'reel' && (
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 to-transparent p-4 pt-10 text-base font-semibold text-white">{headline}</div>
            )}
            {format === 'reel' && <span className="absolute left-2 top-2 flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-[11px] text-white"><Film className="size-3" />Reel</span>}
            {photos.length > 1 && format === 'post' && <span className="absolute right-2 top-2 rounded-full bg-black/60 px-2 py-0.5 text-[11px] tabular-nums text-white">1/{photos.length}</span>}
          </div>
          {format !== 'story' && (
            <p className="line-clamp-6 whitespace-pre-line px-3 py-2.5 text-xs leading-relaxed">{caption || <span className="text-muted-foreground">Your caption shows here.</span>}
              {tags.length > 0 && <span className="text-brand">{'\n\n'}{tags.join(' ')}</span>}</p>
          )}
        </div>
      </div>
    </aside>
  )
}

function Done({ post, tz, live, onAnother }: { post: Post; tz: string; live: boolean; onAnother: () => void }) {
  const results = Object.entries(post.results ?? {})
  const making = post.creative?.video?.status === 'rendering'
  const title = post.status === 'published' ? (live ? 'Posted' : 'Posted (test mode)')
    : making ? 'Making your video' : post.status === 'scheduled' ? 'Scheduled' : post.status === 'awaiting_approval' ? 'Saved as a draft' : 'Not posted'
  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-8">
      <div className="rounded-2xl border bg-card p-8 text-center animate-in fade-in zoom-in-95">
        {making ? <Loader2 className="mx-auto size-12 animate-spin text-brand" /> : <CheckCircle2 className={cn('mx-auto size-12', post.status === 'failed' ? 'text-st-failed' : 'text-st-published')} />}
        <h1 className="mt-4 text-2xl font-semibold">{title}</h1>
        <p className="mt-2 text-muted-foreground">
          {making ? 'It takes about half a minute. It goes out as soon as it’s ready; you can leave this page.'
            : post.status === 'published' ? 'It’s out.' : post.status === 'failed' ? (post.error ?? 'It didn’t go out.')
            : `${fmt(post.scheduled_at, tz, { weekday: 'long', day: 'numeric', month: 'long' })} at ${timeOf(post.scheduled_at, tz)}.`}
        </p>
        {results.length > 0 && (
          <ul className="mx-auto mt-4 max-w-sm space-y-1 text-left text-sm">
            {results.map(([pl, r]) => (
              <li key={pl} className="flex items-center justify-between gap-2">
                <span>{PLATFORM_META[pl as Platform]?.label ?? pl}</span>
                <span className={cn('flex items-center gap-2', r?.status === 'failed' ? 'text-st-failed' : 'text-muted-foreground')}>{r?.error ?? r?.status}
                  {r?.url && <a href={r.url} target="_blank" rel="noopener" className="inline-flex items-center gap-1 text-brand hover:underline">Open <ExternalLink className="size-3" /></a>}</span>
              </li>
            ))}
          </ul>
        )}
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          <Button render={<Link to={`/app/calendar?day=${dayKey(post.scheduled_at, tz)}`} />} nativeButton={false}><CalendarClock />See it in the calendar</Button>
          <Button variant="outline" onClick={onAnother}>Write another</Button>
        </div>
      </div>
    </div>
  )
}
