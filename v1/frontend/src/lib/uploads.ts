import { toast } from 'sonner'
import { api, ApiError, errorText } from './api'

// Photo uploads (brand kit and campaign photos). Same limits as the server checks, so a
// file that would be refused is caught before it is sent: brand.py / media/uploads.py.
export const ACCEPT = 'image/jpeg,image/png,image/webp'
const ALLOWED = new Set(ACCEPT.split(','))
const MAX_BYTES = 12 * 1024 * 1024

export interface BrandSettings {
  primary: string | null
  accent: string | null
  colours_set_by_owner: boolean
  effective: { primary: string; accent: string }
  rights_acknowledged_at: string | null
  rights_text: string
  has_logo: boolean
}

export interface Asset {
  id: string
  kind: 'style' | 'logo' | 'office' | 'team' | 'locality'
  filename: string
  note?: string
  suburb?: string
}

/** Opens the file picker. Resolves with nothing if the owner cancels. */
export function pickFiles(multiple: boolean): Promise<File[]> {
  return new Promise(resolve => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = ACCEPT
    input.multiple = multiple
    input.onchange = () => resolve([...(input.files ?? [])])
    input.click()
  })
}

/** Uploads one at a time so one bad file doesn't sink the rest. Returns how many landed. */
export async function uploadFiles(url: string, files: File[], fields: Record<string, string> = {}) {
  let ok = 0
  for (const file of files) {
    if (!ALLOWED.has(file.type)) { toast.error(`${file.name}: only JPG, PNG or WebP images.`); continue }
    if (file.size > MAX_BYTES) { toast.error(`${file.name}: larger than 12 MB.`); continue }
    const form = new FormData()
    form.append('file', file)
    for (const [k, v] of Object.entries(fields)) form.append(k, v)
    try {
      await api(url, { method: 'POST', body: form })
      ok++
    } catch (e) {
      toast.error(`${file.name}: ${e instanceof ApiError ? e.message : 'upload failed'}`)
    }
  }
  return ok
}

/** The one-time "I have permission to use these photos" confirmation, asked before the
 *  first photo that could be published. Style references never need it. */
export async function ensureRights(): Promise<boolean> {
  const s = await api<BrandSettings>('/api/brand/settings')
  if (s.rights_acknowledged_at) return true
  if (!window.confirm(s.rights_text)) return false
  await api('/api/brand/settings', { method: 'PUT', json: { rights_acknowledged: true } })
  return true
}

/** POST a form with upload progress (0-1), for big files such as videos: fetch() can't
 *  report how much has been sent. Same-origin, so the session cookie goes with it, and
 *  errors come back as the same ApiError with the server's message as api() gives. */
export function uploadWithProgress<T>(url: string, form: FormData, onProgress: (fraction: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', url)
    xhr.withCredentials = true
    xhr.upload.onprogress = e => { if (e.lengthComputable) onProgress(e.loaded / e.total) }
    xhr.onload = () => {
      let body: unknown = null
      try { body = JSON.parse(xhr.responseText) } catch { body = null }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as T)
      else reject(new ApiError(errorText(body, xhr.status), xhr.status, null))
    }
    xhr.onerror = () => reject(new ApiError('The upload was interrupted. Check your connection and try again.', 0, null))
    xhr.send(form)
  })
}

export const VIDEO_ACCEPT = 'video/mp4,video/quicktime,video/x-m4v,video/webm,video/3gpp,.mp4,.mov,.m4v,.webm,.3gp'
export const VIDEO_MAX_BYTES = 250 * 1024 * 1024

/** Opens the file picker for one video. */
export function pickVideo(): Promise<File | null> {
  return new Promise(resolve => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = VIDEO_ACCEPT
    input.onchange = () => resolve(input.files?.[0] ?? null)
    input.click()
  })
}
