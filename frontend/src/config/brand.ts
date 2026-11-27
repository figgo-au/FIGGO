// Everything that names the product lives here, so a change of wording or a logo is made
// once and every page follows. Nothing else in the code spells the name out.

import logoSrc from '@/assets/brand/figgo-logo.png'
import logoDarkSrc from '@/assets/brand/figgo-logo-dark.png'
import logoFullSrc from '@/assets/brand/figgo-logo-full.png'
import markSrc from '@/assets/brand/figgo-mark.png'

// The logo files (4 Nov 2026) are cleaned-up PNGs: Sadaf's logo, cut out of an image with
// ChatGPT, then given a truly transparent background. Replace them with the designer's
// originals (ideally SVG) when those exist: change the files and the sizes below, and every
// page follows. width and height are each file's real pixel size, so the browser reserves
// the right space before the image arrives and nothing jumps.
export const brand = {
  name: 'FIGGO',
  tagline: 'Everything, figured out.',
  description: 'For businesses in Australia.',
  logo: {
    // The fig and the word FIGGO, without the tagline: small sizes (header, account pages).
    wordmark: { src: logoSrc, width: 348, height: 120 },
    // The same with cream lettering, for the dark theme. Made 7 Nov from the wordmark (its
    // dark green lettering recoloured; fig and leaf untouched): a stand-in until Sadaf
    // supplies an official light-lettering version.
    wordmarkDark: { src: logoDarkSrc, width: 348, height: 120 },
    // With "EVERYTHING, FIGURED OUT!" underneath: only where it is shown big enough to read.
    // textInset: how far in (pixels of this file) that line starts, so text set under the
    // logo can line up with it. Measure it again if the file changes.
    full: { src: logoFullSrc, width: 484, height: 200, textInset: 40 },
    // The fig on its own: decoration (the landing page hero).
    mark: { src: markSrc, width: 303, height: 360 },
  },
  country: 'Australia',
}
