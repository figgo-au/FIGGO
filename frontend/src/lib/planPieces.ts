// The plan as the owner edits it on the product's page: one piece per picture and the reel,
// each changed, removed or added on its own. Pure functions over ListingChoices (the same
// choices the Add product steps and the assistant save), so saving is the same PUT.
//
// Piece ids match the backend's (agent/pieces.py): "profile", "instagram-1", "facebook-2",
// "reel". A place with no template chosen makes one picture in a style FIGGO picks.

import {
  PLACES, REEL_NAME, defaultChoices, place, sharesInstagram, type ListingChoices, type PlatformId,
} from '@/lib/listingChoices'

export type PlanPiece =
  | { id: string; kind: 'picture'; place: PlatformId; index: number; template: string | null; alsoFacebook: boolean }
  | { id: 'reel'; kind: 'reel'; template: string | null }

export function piecesOf(c: ListingChoices): PlanPiece[] {
  const pieces: PlanPiece[] = []
  for (const p of PLACES) {
    const choice = c.pictures[p.id]
    if (!choice.on || (p.id === 'facebook' && sharesInstagram(c))) continue
    const templates: (string | null)[] = choice.templates.length ? choice.templates : [null]
    templates.slice(0, p.maxTemplates).forEach((template, i) => pieces.push({
      id: p.id === 'profile' ? 'profile' : `${p.id}-${i + 1}`, kind: 'picture', place: p.id, index: i,
      template, alsoFacebook: p.id === 'instagram' && sharesInstagram(c),
    }))
  }
  if (c.reel.on) pieces.push({ id: 'reel', kind: 'reel', template: c.reel.template })
  return pieces
}

// "Instagram picture 2", "Profile image", "Product reel".
export function pieceTitle(piece: PlanPiece, c: ListingChoices): string {
  if (piece.kind === 'reel') return REEL_NAME
  if (piece.place === 'profile') return 'Profile image'
  const several = piecesOf(c).filter(p => p.kind === 'picture' && p.place === piece.place).length > 1
  return `${place(piece.place).name} picture${several ? ` ${piece.index + 1}` : ''}`
}

const copy = (c: ListingChoices): ListingChoices => structuredClone(c)

// The styles a picture can change to: its place's, less the ones its sister pictures use.
export function stylesFor(piece: Extract<PlanPiece, { kind: 'picture' }>, c: ListingChoices) {
  const used = c.pictures[piece.place].templates.filter((_, i) => i !== piece.index)
  return place(piece.place).templates.filter(t => !used.includes(t.id))
}

// "Let FIGGO choose" only for a place's only picture: with several, each needs its own style.
export const canLetFiggoChoose = (piece: PlanPiece, c: ListingChoices) =>
  piece.kind === 'reel' || piecesOf(c).filter(p => p.kind === 'picture' && p.place === piece.place).length === 1

export function setStyle(c: ListingChoices, piece: PlanPiece, template: string | null): ListingChoices {
  const next = copy(c)
  if (piece.kind === 'reel') { next.reel.template = template; return next }
  const chosen = next.pictures[piece.place]
  if (template === null) chosen.templates = []
  else if (!chosen.templates.length) chosen.templates = [template]
  else chosen.templates[piece.index] = template
  return next
}

export function removePiece(c: ListingChoices, piece: PlanPiece): ListingChoices {
  const next = copy(c)
  if (piece.kind === 'reel') { next.reel.on = false; return next }
  const chosen = next.pictures[piece.place]
  if (chosen.templates.length > 1) {
    chosen.templates.splice(piece.index, 1)
    return next
  }
  chosen.on = false
  chosen.templates = []
  // Facebook reusing Instagram's pictures goes with them, rather than making its own.
  if (piece.place === 'instagram' && next.pictures.facebook.sameAsInstagram) next.pictures.facebook.on = false
  return next
}

// What can be added: a place not chosen yet, another picture where there's room, the reel.
export type Addable = { what: 'picture'; place: PlatformId; label: string } | { what: 'reel'; label: string }

export function addables(c: ListingChoices): Addable[] {
  const out: Addable[] = []
  for (const p of PLACES) {
    const choice = c.pictures[p.id]
    if (p.id === 'facebook' && sharesInstagram(c)) continue
    if (!choice.on) out.push({ what: 'picture', place: p.id, label: p.id === 'profile' ? 'Profile image' : `${p.name} picture` })
    else if (Math.max(1, choice.templates.length) < p.maxTemplates) out.push({ what: 'picture', place: p.id, label: `Another ${p.name} picture` })
  }
  if (!c.reel.on) out.push({ what: 'reel', label: REEL_NAME })
  return out
}

export function addPiece(c: ListingChoices, add: Addable): ListingChoices {
  const next = copy(c)
  if (add.what === 'reel') { next.reel.on = true; return next }
  const chosen = next.pictures[add.place]
  if (!chosen.on) {
    chosen.on = true
    chosen.templates = []
    if (add.place === 'facebook') chosen.sameAsInstagram = false
    return next
  }
  // A second picture needs its own style, and so does the first: give each an unused one.
  const free = place(add.place).templates.filter(t => !t.needsOffer && !chosen.templates.includes(t.id)).map(t => t.id)
  if (!chosen.templates.length) chosen.templates = free.slice(0, 2)
  else if (free[0]) chosen.templates.push(free[0])
  return next
}

// A plan with nothing in it yet: what choosing a look from the gallery starts from.
export function emptyChoices(): ListingChoices {
  const c = defaultChoices()
  c.pictures.profile.on = false
  c.pictures.facebook.on = false
  c.reel.on = false
  return c
}

// Choosing a look from the gallery: a picture in that look for the place (or the reel in
// it). Returns the new plan, or why it can't be added.
export function chooseLook(c: ListingChoices, template: string, where: PlatformId | 'reel'):
  { choices: ListingChoices } | { full: string } {
  const next = copy(c)
  if (where === 'reel') {
    next.reel.on = true
    next.reel.template = template
    return { choices: next }
  }
  const p = place(where)
  const chosen = next.pictures[where]
  if (where === 'facebook' && chosen.sameAsInstagram) chosen.sameAsInstagram = false
  if (!chosen.on) {
    chosen.on = true
    chosen.templates = [template]
    return { choices: next }
  }
  if (chosen.templates.includes(template)) return { choices: next }
  if (where === 'profile' || !chosen.templates.length) {
    chosen.templates = [template]                    // the profile image, or FIGGO's pick, takes this look
    return { choices: next }
  }
  if (chosen.templates.length >= p.maxTemplates) {
    return { full: `${p.name} already has ${p.maxTemplates} pictures in your plan. Remove one first.` }
  }
  chosen.templates.push(template)
  return { choices: next }
}

// Instagram's pictures used on Facebook too, or not.
export function setAlsoFacebook(c: ListingChoices, on: boolean): ListingChoices {
  const next = copy(c)
  next.pictures.facebook = on
    ? { on: true, templates: [], note: '', logo: false, sameAsInstagram: true }
    : { ...next.pictures.facebook, on: false, sameAsInstagram: false }
  return next
}
