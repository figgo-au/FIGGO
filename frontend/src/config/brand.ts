// Everything that names the product lives here, so a change of wording or a logo is made
// once and every page follows. Nothing else in the code spells the name out.

export const brand = {
  name: 'FIGGO',
  tagline: 'Everything, figured out.',
  description: 'For businesses in Australia that run on enquiries.',
  // Set to a path in public/ (e.g. '/logo.svg') once a logo exists. Until then the
  // wordmark is drawn from `name` with a simple mark beside it (components/brand/Logo).
  logoSrc: null as string | null,
  country: 'Australia',
}
