// Everything that names the product lives here. There is no name, logo or domain yet:
// when there is, change these values (and drop a logo file into public/) and every page,
// title and email link follows. Nothing else in the code spells the name out.

export const brand = {
  name: 'CareTide',
  tagline: 'Your marketing person, as software.',
  description:
    'Plans, writes and publishes your social posts every week. You approve each one with a tap.',
  // Set to a path in public/ (e.g. '/logo.svg') once a logo exists. Until then the
  // wordmark is drawn from `name` with a simple mark beside it.
  logoSrc: null as string | null,
  contactEmail: 'hello@example.com',
  // Colour scheme, one of the ids in src/lib/palette.ts (defined in src/index.css).
  // Royal & gold chosen 2026-10-02. Open any page with ?palette to compare the others.
  // If you change it, also change the fallback at the top of index.html (it avoids a flash).
  palette: 'royal' as 'cobalt' | 'navy' | 'emerald' | 'royal' | 'ocean' | 'harbour' | 'slate',
  country: 'Australia',
}
