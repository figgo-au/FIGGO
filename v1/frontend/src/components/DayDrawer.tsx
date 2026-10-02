import { useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { MessageSquarePlus } from 'lucide-react'
import { PostEditor } from '@/components/PostEditor'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { dayKey, fmt, zonedToUtcIso } from '@/lib/posts'
import { useBusiness, useCampaigns } from '@/lib/queries'

// One day's posts, each in a full editor, sliding in from the right. Opened from anywhere
// in the app by putting ?day=YYYY-MM-DD in the URL, so the dashboard, calendar and any
// future screen share it, and the browser's back button closes it.

export function useOpenDay() {
  const [params, setParams] = useSearchParams()
  return (day: string) => { const next = new URLSearchParams(params); next.set('day', day); setParams(next) }
}

export function DayDrawer() {
  const [params, setParams] = useSearchParams()
  const day = params.get('day')
  const campaigns = useCampaigns()
  const tz = useBusiness().data?.profile.timezone ?? 'Australia/Sydney'

  const posts = useMemo(() => {
    if (!day) return []
    return (campaigns.data ?? []).flatMap(c => c.posts.map(p => ({ post: p, title: c.title })))
      .filter(x => dayKey(x.post.scheduled_at, tz) === day)
      .sort((a, b) => a.post.scheduled_at.localeCompare(b.post.scheduled_at))
  }, [campaigns.data, day, tz])

  const close = () => { const next = new URLSearchParams(params); next.delete('day'); setParams(next) }
  const valid = !!day && /^\d{4}-\d{2}-\d{2}$/.test(day)
  const title = valid ? fmt(zonedToUtcIso(day, '12:00', tz), tz, { weekday: 'long', day: 'numeric', month: 'long' }) : ''

  return (
    <Sheet open={valid} onOpenChange={o => { if (!o) close() }}>
      <SheetContent side="right" className="gap-0 overflow-y-auto p-0 data-[side=right]:w-full data-[side=right]:sm:max-w-xl">
        <SheetHeader className="sticky top-0 z-10 border-b bg-popover/95 px-5 py-4 pr-14 backdrop-blur">
          <SheetTitle className="text-lg">{title}</SheetTitle>
          <SheetDescription>
            {posts.length ? `${posts.length} post${posts.length > 1 ? 's' : ''}` : 'Nothing scheduled on this day.'}
          </SheetDescription>
        </SheetHeader>
        <div className="space-y-4 p-5">
          {posts.map(({ post, title }) => <PostEditor key={post.id} post={post} tz={tz} campaignTitle={title} />)}
          {!posts.length && (
            <div className="rounded-xl border border-dashed p-8 text-center">
              <p className="text-sm text-muted-foreground">Want something on this day? Ask for a campaign, or drag a post here on the calendar.</p>
              <Button render={<Link to="/app/campaign" />} nativeButton={false} variant="outline" className="mt-4">
                <MessageSquarePlus /> New campaign
              </Button>
            </div>
          )}
        </div>
      </SheetContent>
    </Sheet>
  )
}
