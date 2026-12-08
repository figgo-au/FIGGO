import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { LoaderCircle, Trash2 } from 'lucide-react'
import { Notice, Panel } from '@/components/app/page'
import { Button } from '@/components/ui/button'
import { brand } from '@/config/brand'
import { api } from '@/lib/api'

// The end of a listing's page: delete it, after saying plainly what goes with it.
//   DELETE /api/products/{id}    refused (409) while something is being made or posted

export function DeleteProduct({ productId, name }: { productId: string; name: string }) {
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const remove = () => {
    setBusy(true)
    setError(null)
    api(`/api/products/${productId}`, { method: 'DELETE' })
      .then(() => navigate('/listings', { replace: true }))
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : 'That listing couldn’t be deleted.')
        setBusy(false)
      })
  }

  return (
    <Panel title="Delete this listing" id="delete">
      {!asking ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between xl:flex-col xl:items-start">
          <p className="text-sm text-muted-foreground">Remove {name} and everything made for it from {brand.name}.</p>
          <Button type="button" variant="destructive" onClick={() => setAsking(true)}>
            <Trash2 aria-hidden="true" />Delete listing
          </Button>
        </div>
      ) : (
        <div role="alertdialog" aria-labelledby="delete-question" className="space-y-4">
          <p id="delete-question" className="font-medium">Delete {name}?</p>
          <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
            <li>Its photos, plans, and the pictures and reels made for it are deleted.</li>
            <li>FIGGO’s copies of its posts are deleted. Posts already on Instagram or Facebook stay there.</li>
            <li>Credits already used this month aren’t given back.</li>
          </ul>
          <p className="text-sm font-medium">This can’t be undone.</p>
          {error && <Notice>{error}</Notice>}
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button type="button" variant="destructive" onClick={remove} disabled={busy}>
              {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Trash2 aria-hidden="true" />}
              {busy ? 'Deleting…' : 'Yes, delete it'}
            </Button>
            <Button type="button" variant="ghost" onClick={() => { setAsking(false); setError(null) }} disabled={busy} autoFocus>
              Keep it
            </Button>
          </div>
        </div>
      )}
    </Panel>
  )
}
