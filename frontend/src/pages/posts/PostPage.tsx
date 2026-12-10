import { useCallback, useEffect, useId, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CircleCheck, ExternalLink, FlaskConical, LoaderCircle, RefreshCw, Send } from 'lucide-react'
import { BackLink, Loading, Notice, PageHeader, Panel } from '@/components/app/page'
import { FormField, textareaClass } from '@/components/FormField'
import { PlatformIcon } from '@/components/insights/PlatformIcon'
import { PostPicture } from '@/components/posts/PostRow'
import { Button } from '@/components/ui/button'
import { Pill } from '@/components/ui/pill'
import { cn } from '@/lib/utils'
import { api } from '@/lib/api'
import { PLATFORMS, PLATFORM_NAME, type Platform } from '@/lib/connections'
import {
  CAPTION_MAX, approvePost, canEdit, canPublish, canRetry, captionProblem, getPost, isPublishing,
  linkedAccounts, postStatus, publicationStatus, publishPost, publishQuestion, retryPlatforms,
  saveCaption, shortDate, type Post,
} from '@/lib/posts'
import type { Product } from '@/lib/products'

// One post (/posts/:id): check the picture and caption, approve it, choose where, publish,
// and see each platform's result. The server decides what is allowed at each step and says
// why not; this screen shows its sentences as they are.

// How often to look again while a post is publishing. The server asks the provider at most
// every 10 seconds itself (publishing/flow.py), so asking more often gains nothing.
const CHECK_EVERY_MS = 10_000

type Linked = Partial<Record<Platform, string>>
type Load =
  | { kind: 'loading' }
  | { kind: 'failed'; message: string }
  | { kind: 'ready'; post: Post; productName: string | null; linked: Linked | null }

const message = (err: unknown) => err instanceof Error ? err.message : 'Something went wrong.'

export function PostPage() {
  const { id = '' } = useParams()
  return <PostView key={id} id={id} />
}

function PostView({ id }: { id: string }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const setPost = useCallback((post: Post) =>
    setLoad(l => l.kind === 'ready' ? { ...l, post } : l), [])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    getPost(id, signal)
      .then(async post => {
        // The product's name and the linked accounts help, but the post shows without them.
        const [product, linked] = await Promise.all([
          api<Product>(`/api/products/${post.product_id}`, { signal }).catch(() => null),
          linkedAccounts(signal).catch(() => null),
        ])
        if (!signal.aborted) setLoad({ kind: 'ready', post, productName: product?.name ?? null, linked })
      })
      .catch((err: unknown) => { if (!signal.aborted) setLoad({ kind: 'failed', message: message(err) }) })
    return () => controller.abort()
  }, [id])

  // While it publishes, look again every few seconds until it lands. Each answer is a new
  // post object, which runs this again: one check at a time, never a pile of timers.
  const current = load.kind === 'ready' ? load.post : null
  useEffect(() => {
    if (!current || !isPublishing(current)) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      getPost(id, controller.signal).then(setPost).catch(() => {
        if (!controller.signal.aborted) setPost({ ...current })              // missed: try again later
      })
    }, CHECK_EVERY_MS)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [id, current, setPost])

  if (load.kind === 'loading') return <Loading label="Loading the post…" />
  if (load.kind === 'failed') {
    return (
      <div className="mx-auto max-w-5xl space-y-5">
        <BackLink to="/posts">Posts</BackLink>
        <Notice onRetry={() => window.location.reload()}>{load.message}</Notice>
      </div>
    )
  }

  const { post, productName, linked } = load
  const status = postStatus(post)
  return (
    <article className="mx-auto max-w-5xl">
      <PageHeader back={{ to: '/posts', label: 'Posts' }} eyebrow="Post"
        title={productName ?? 'Post'}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Pill tone={status.tone}>{status.label}</Pill>
            <span className="text-sm">Made {shortDate(post.created_at)}</span>
            <Link to={`/listings/${post.product_id}`} className="text-sm font-medium text-primary underline-offset-4 hover:underline">
              Open the listing
            </Link>
          </span>
        } />

      {post.practice && (
        <Notice tone="attention" icon={FlaskConical} title="Practice mode" className="mb-6">
          This server doesn’t really post anything. You can try every step, and nothing reaches
          Instagram or Facebook.
        </Notice>
      )}
      <div className={cn('grid items-start gap-6', post.status !== 'draft' && 'lg:grid-cols-[minmax(0,1fr)_22rem]')}>
        {/* Once approved, what happens next (or what happened) comes first: on a phone the
            post itself is a long scroll, and a failure's reason mustn't hide below it. On wide
            screens it sits beside the post instead, so both are in view. */}
        {post.status !== 'draft' && (
          <div className="lg:sticky lg:top-6 lg:col-start-2 lg:row-start-1">
            <PublishPanel post={post} linked={linked} onChange={setPost} />
          </div>
        )}
        <div className="lg:col-start-1 lg:row-start-1"><PostPanel post={post} onChange={setPost} /></div>
      </div>
    </article>
  )
}

// The picture and the caption: editable while it's a draft, then approved and fixed.
function PostPanel({ post, onChange }: { post: Post; onChange: (post: Post) => void }) {
  const fieldId = useId()
  const [caption, setCaption] = useState(post.caption)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'save' | 'approve' | null>(null)
  const editing = canEdit(post)
  const changed = caption.trim() !== post.caption
  const problem = captionProblem(caption)

  async function save(): Promise<Post | null> {
    if (problem) { setError(problem); return null }
    const saved = await saveCaption(post.id, caption)
    onChange(saved)
    setCaption(saved.caption)
    return saved
  }

  async function run(kind: 'save' | 'approve') {
    setBusy(kind)
    setError(null)
    try {
      if (kind === 'save' || changed) {
        if (!(await save())) return
      }
      if (kind === 'approve') onChange(await approvePost(post.id))
    } catch (err) {
      setError(message(err))                      // what they typed stays in the box
    } finally {
      setBusy(null)
    }
  }

  const spinner = <LoaderCircle aria-hidden="true" className="animate-spin" />
  return (
    <Panel title={editing ? 'Check the post' : 'The post'}
      description={editing
        ? 'This is what will be posted. Change the caption if you like, then approve it.'
        : post.approved_at ? `Approved ${shortDate(post.approved_at)}. The picture and caption are now fixed.` : undefined}>
      <div className="grid gap-5 sm:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]">
        {/* Capped on phones, so the caption is near the top; beside it from 640px. */}
        <PostPicture post={post} alt="The post’s picture" className="aspect-4/5 w-full max-w-56 rounded-lg sm:max-w-none" />
        <div className="min-w-0">
          {editing ? (
            <FormField id={fieldId} label="Caption" error={error ?? undefined}
              hint={`${caption.trim().length.toLocaleString('en-AU')} of ${CAPTION_MAX.toLocaleString('en-AU')} characters`}>
              <textarea id={fieldId} value={caption} rows={10} disabled={busy !== null}
                aria-describedby={error ? `${fieldId}-error` : `${fieldId}-hint`} aria-invalid={!!error || undefined}
                onChange={e => { setCaption(e.target.value); setError(null) }} className={textareaClass} />
            </FormField>
          ) : (
            <p className="rounded-lg bg-background px-4 py-3.5 leading-relaxed wrap-break-word whitespace-pre-line">{post.caption}</p>
          )}
        </div>
      </div>

      {editing && (
        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center">
          <Button disabled={busy !== null} onClick={() => void run('approve')}>
            {busy === 'approve' ? spinner : <CircleCheck aria-hidden="true" />}
            {busy === 'approve' ? 'Approving…' : changed ? 'Save and approve' : 'Approve post'}
          </Button>
          {changed && (
            <Button variant="outline" disabled={busy !== null} onClick={() => void run('save')}>
              {busy === 'save' && spinner}{busy === 'save' ? 'Saving…' : 'Save caption'}
            </Button>
          )}
          <p className="text-sm text-muted-foreground sm:ml-2">Approving fixes the picture and caption. You choose where to post it next.</p>
        </div>
      )}
    </Panel>
  )
}

// Where it goes: choose the linked accounts and publish; afterwards each platform's result,
// with Try again for the ones that didn't publish.
function PublishPanel({ post, linked, onChange }: { post: Post; linked: Linked | null; onChange: (post: Post) => void }) {
  const legendId = useId()
  const [chosen, setChosen] = useState<Platform[]>(() => PLATFORMS.filter(p => linked?.[p]))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function send(platforms: Platform[], question: string) {
    if (!window.confirm(question)) return
    setBusy(true)
    setError(null)
    try {
      onChange(await publishPost(post.id, platforms))
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  const where = (platforms: Platform[]) =>
    platforms.map(p => linked?.[p] ? `${linked[p]} on ${PLATFORM_NAME[p]}` : PLATFORM_NAME[p])
  const spinner = <LoaderCircle aria-hidden="true" className="animate-spin" />

  if (canPublish(post)) {
    const toggle = (p: Platform) => setChosen(c => c.includes(p) ? c.filter(x => x !== p) : [...c, p])
    return (
      <Panel title="Publish" description="Choose where it goes. It’s posted straight away.">
        {linked === null && (
          <Notice className="mb-5">We couldn’t check your linked accounts just now. Reload the page to try again.</Notice>
        )}
        <fieldset aria-labelledby={legendId} disabled={busy} className="space-y-2">
          <legend id={legendId} className="sr-only">Where to publish</legend>
          {PLATFORMS.map(p => linked?.[p] ? (
            <label key={p} className="flex cursor-pointer items-center gap-3 rounded-lg border p-3.5 has-checked:border-primary has-checked:bg-leaf-soft">
              <input type="checkbox" checked={chosen.includes(p)} onChange={() => toggle(p)} className="size-4 accent-primary" />
              <PlatformIcon platform={p} className="size-8" />
              <span className="min-w-0">
                <span className="block font-medium">{PLATFORM_NAME[p]}</span>
                <span className="block text-sm wrap-break-word text-muted-foreground">{linked[p]}</span>
              </span>
            </label>
          ) : (
            <div key={p} className="flex items-center gap-3 rounded-lg border border-dashed p-3.5">
              <PlatformIcon platform={p} className="size-8 opacity-60" />
              <p className="min-w-0 text-sm text-muted-foreground">
                {PLATFORM_NAME[p]} isn’t linked.{' '}
                <Link to="/settings/connections" className="font-medium text-primary underline-offset-4 hover:underline">Link it in Connections</Link>
              </p>
            </div>
          ))}
        </fieldset>
        {error && <Notice className="mt-5">{error}</Notice>}
        <div className="mt-6">
          <Button disabled={busy || chosen.length === 0}
            onClick={() => void send(chosen, publishQuestion(where(chosen), post.practice))}>
            {busy ? spinner : <Send aria-hidden="true" />}{busy ? 'Publishing…' : 'Publish now'}
          </Button>
        </div>
      </Panel>
    )
  }

  const retry = retryPlatforms(post)
  return (
    <Panel title="Where it went">
      {isPublishing(post) && (
        <p role="status" className="mb-4 flex items-center gap-2 text-sm text-muted-foreground">
          {spinner}Publishing. This page checks again every few seconds.
        </p>
      )}
      <ul className="space-y-3">
        {post.publications.map(p => {
          const s = publicationStatus(p)
          return (
            <li key={p.platform} className="flex items-start gap-3 rounded-lg bg-background p-3.5">
              <PlatformIcon platform={p.platform} className="size-8" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{PLATFORM_NAME[p.platform]}</span>
                  <Pill tone={s.tone}>{s.label}</Pill>
                </div>
                {p.url && (
                  <a href={p.url} target="_blank" rel="noopener noreferrer"
                    className="mt-1 inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-primary underline-offset-4 hover:underline">
                    View on {PLATFORM_NAME[p.platform]} <ExternalLink className="size-3.5" aria-hidden="true" />
                    <span className="sr-only">(opens in a new tab)</span>
                  </a>
                )}
                {p.status === 'published' && p.practice && (
                  <p className="mt-1 text-sm text-muted-foreground">Practice only: nothing was really posted.</p>
                )}
                {p.status === 'failed' && p.error && <p className="mt-1 text-sm text-destructive">{p.error}</p>}
              </div>
            </li>
          )
        })}
      </ul>
      {error && <Notice className="mt-5">{error}</Notice>}
      {canRetry(post) && retry.length > 0 && (
        <div className="mt-6">
          <Button variant="outline" disabled={busy}
            onClick={() => void send([], publishQuestion(where(retry), post.practice))}>
            {busy ? spinner : <RefreshCw aria-hidden="true" />}
            {busy ? 'Trying again…' : `Try again on ${retry.map(p => PLATFORM_NAME[p]).join(' and ')}`}
          </Button>
        </div>
      )}
    </Panel>
  )
}
