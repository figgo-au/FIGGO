import type { ReactNode } from 'react'

// The agent replies in light markdown: paragraphs, bullet and numbered lists, small
// headings, **bold**, *italic* and `code`. This turns exactly that into React elements.
// No HTML is ever injected, so nothing the model writes can run as markup.

function inline(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = []
  // Italic must not start on a "**": the regex engine prefers the leftmost match, and the
  // italic pattern starts one character earlier than bold does, so without (?![\s*]) it
  // would swallow "**bold**" as "*" + italic "*bold*" + "*".
  const re = /\*\*(.+?)\*\*|`(.+?)`|(^|[^\w*])\*(?![\s*])(.+?)\*(?=[^\w*]|$)/g
  let last = 0, m: RegExpExecArray | null, n = 0
  while ((m = re.exec(text))) {
    // The italic pattern captures the character before the opening * (m[3]) so that
    // "2*3*4" is not italicised; that character belongs to the plain text before it.
    const before = text.slice(last, m.index) + (m[3] ?? '')
    if (before) out.push(before)
    const k = `${key}-${n++}`
    if (m[1] !== undefined) out.push(<strong key={k} className="font-semibold">{m[1]}</strong>)
    else if (m[2] !== undefined) out.push(<code key={k} className="rounded bg-muted px-1 py-0.5 text-[0.9em]">{m[2]}</code>)
    else out.push(<em key={k}>{m[4]}</em>)
    last = re.lastIndex
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = []
  let list: { ordered: boolean; items: ReactNode[] } | null = null
  const flush = () => {
    if (!list) return
    const k = `l${blocks.length}`
    blocks.push(list.ordered
      ? <ol key={k} className="ml-5 list-decimal space-y-1">{list.items}</ol>
      : <ul key={k} className="ml-5 list-disc space-y-1">{list.items}</ul>)
    list = null
  }
  text.split('\n').forEach((raw, i) => {
    const line = raw.trim()
    if (!line) { flush(); return }
    const ul = line.match(/^[-*•]\s+(.*)$/)
    const ol = line.match(/^\d+[.)]\s+(.*)$/)
    if (ul || ol) {
      const ordered = !!ol
      if (!list || list.ordered !== ordered) { flush(); list = { ordered, items: [] } }
      list.items.push(<li key={i}>{inline((ul ?? ol)![1], `i${i}`)}</li>)
      return
    }
    flush()
    const h = line.match(/^#{1,4}\s+(.*)$/)
    blocks.push(h
      ? <p key={i} className="font-semibold">{inline(h[1], `h${i}`)}</p>
      : <p key={i}>{inline(line, `p${i}`)}</p>)
  })
  flush()
  return <div className="space-y-2.5">{blocks}</div>
}
