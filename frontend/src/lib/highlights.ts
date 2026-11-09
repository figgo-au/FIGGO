// "What's working": the sentences under each platform's card (Kalam approved the wording,
// 9 Nov 2026). The server decides the facts (backend/insights/highlights.py: minimums, the
// "1.5 times and 10 more" rule, the median); this file only words them, and never adds a
// claim the facts don't make. It says "get more views", never "works better": the numbers
// show what happened, not why.

import {
  formatCount, formatDate, kindName, type Highlight, type PlatformCard, type Platform, type Post, type Side,
} from '@/lib/insights'

export { kindName }

export type Line = {
  key: string
  lead: string | null     // shown in bold, when there is a clear finding
  text: string
  post?: Post             // the post it is about, shown so the owner can see which one
}

// What else to try when every recent post is the same kind, in order of preference.
const OTHER_KINDS: Record<Platform, string[]> = {
  instagram: ['carousel', 'reel', 'image'],
  facebook: ['image', 'video', 'reel'],
}

// Views as people say them: the usual is a median and can be a half (3.5), shown whole.
const views = (n: number) => formatCount(Math.round(n))

// "6.7", "3": one decimal place at most, none when it is whole.
const times = (n: number) => n.toLocaleString('en-AU', { maximumFractionDigits: 1 })

function bestPost(fact: Highlight, card: PlatformCard, timeZone?: string): Line | null {
  if (!fact.enough) {
    // Posts still being counted will count soon: asking for more now would be wrong.
    const waiting = card.groups.all.posts_counting
    const needed = Math.max(0, fact.needed - waiting)
    return needed === 0
      ? { key: 'best_post', lead: null, text: 'Check back once your new posts have been counted.' }
      // "Publish", not "Post": "Post 4 more" was read as "post number 4" (Kalam, 9 Nov).
      : { key: 'best_post', lead: null, text: `Publish ${needed} more ${needed === 1 ? 'post' : 'posts'} to see what's working.` }
  }
  if (fact.best === null || fact.usual === null) return null
  if (fact.times !== null) {
    const day = formatDate(fact.post?.published_at, timeZone)
    const which = `your ${kindName(fact.post?.media_type)}${day ? ` from ${day}` : ''}`
    return {
      key: 'best_post',
      lead: `Your best post: ${which}, with ${views(fact.best)} views.`,
      text: `That's about ${times(fact.times)} times your usual ${views(fact.usual)}.`,
      ...(fact.post ? { post: fact.post } : {}),
    }
  }
  return {
    key: 'best_post', lead: null,
    text: `Your best post got ${views(fact.best)} views. Most of your posts get about ${views(fact.usual)}.`,
    ...(fact.post ? { post: fact.post } : {}),
  }
}

const counted = (sides: Side[]) => sides.filter((s): s is Side & { usual: number } => s.usual !== null)

function postTypes(fact: Highlight, platform: Platform): Line | null {
  if (!fact.enough) {
    // Only one kind of post, and enough of it: suggest trying another. Fewer posts than that
    // is covered by the best-post line, so this section never asks twice.
    const [only] = fact.sides
    if (fact.sides.length !== 1 || only.posts < 3) return null
    const others = OTHER_KINDS[platform].filter(k => k !== only.name).slice(0, 2).map(k => kindName(k, true))
    return {
      key: 'post_types', lead: null,
      text: `All your recent posts are ${kindName(only.name, true)}. Try a few ${others.join(' or ')} to compare.`,
    }
  }
  const [first, second] = counted(fact.sides)
  if (!first || !second) return null
  if (fact.winner === first.name) {
    return {
      key: 'post_types',
      lead: `Your ${kindName(first.name, true)} get more views:`,
      text: `usually ${views(first.usual)}, against ${views(second.usual)} for ${kindName(second.name, true)}.`,
    }
  }
  return {
    key: 'post_types', lead: null,
    text: `No clear difference yet between your ${kindName(first.name, true)} (usually ${views(first.usual)} views) `
      + `and ${kindName(second.name, true)} (usually ${views(second.usual)}).`,
  }
}

function origins(fact: Highlight): Line | null {
  const figgo = fact.sides.find(s => s.name === 'figgo')
  const elsewhere = fact.sides.find(s => s.name === 'elsewhere')
  if (!fact.enough || figgo?.usual == null || elsewhere?.usual == null) return null
  if (fact.winner) {
    return {
      key: 'origins', lead: null,
      text: `Posts made through FIGGO usually get ${views(figgo.usual)} views; posts made elsewhere about ${views(elsewhere.usual)}.`,
    }
  }
  return { key: 'origins', lead: null, text: 'Posts made through FIGGO and elsewhere get about the same views.' }
}

// The lines for one card, in the server's order. None for a card with no numbers.
export function whatsWorking(card: PlatformCard, timeZone?: string): Line[] {
  const lines: (Line | null)[] = card.highlights.map(fact => {
    switch (fact.kind) {
      case 'best_post': return bestPost(fact, card, timeZone)
      case 'post_types': return postTypes(fact, card.platform)
      case 'origins': return origins(fact)
      default: return null       // a kind this page doesn't know yet: say nothing
    }
  })
  return lines.filter((line): line is Line => line !== null)
}
