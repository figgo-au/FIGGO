// Everything that names the product lives here, so a change of wording or a logo is made
// once and every page follows. Nothing else in the code spells the name out.

import logoSrc from '@/assets/brand/figgo-logo.png'
import logoDarkSrc from '@/assets/brand/figgo-logo-dark.png'
import logoFullSrc from '@/assets/brand/figgo-logo-full.png'
import markSrc from '@/assets/brand/figgo-mark.png'

// The logo files (30 Nov 2026) come from the high-quality logo and fig in the brand folder,
// cleaned up (a truly transparent background, the faint haze around the shapes removed) and
// made about 3x the largest size each is shown, so they stay sharp on phones. The
// browser-tab icon (favicon.png, linked from index.html) is the fig on a cream square. For
// new files: change the files and the sizes below, and every page follows. width and height
// are each file's real pixel size, so the browser reserves the right space before the image
// arrives and nothing jumps.
export const brand = {
  name: 'FIGGO',
  tagline: 'Everything, figured out.',
  description: 'For businesses in Australia.',
  logo: {
    // The fig and the word FIGGO, without the tagline: small sizes (header, account pages).
    wordmark: { src: logoSrc, width: 436, height: 144 },
    // The same with cream lettering, for the dark theme. Made 30 Nov from the new logo (its
    // dark green lettering and the F's dark stroke turned cream; fig and leaves untouched).
    wordmarkDark: { src: logoDarkSrc, width: 436, height: 144 },
    // With "EVERYTHING, FIGURED OUT!" underneath: only where it is shown big enough to read.
    // textInset: how far in (pixels of this file) that line starts, so text set under the
    // logo can line up with it. Measure it again if the file changes.
    full: { src: logoFullSrc, width: 741, height: 288, textInset: 56 },
    // The fig on its own: decoration (beside log-in and sign-up, the not-found page).
    mark: { src: markSrc, width: 400, height: 451 },
  },
  country: 'Australia',
}
