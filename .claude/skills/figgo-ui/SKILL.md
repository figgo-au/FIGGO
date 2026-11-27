---
name: figgo-ui
description: FIGGO's design rules for the front end. Use whenever you build, change or review anything a person sees in frontend/ (a screen, page, component, form, card, menu entry, empty or error state, colours or styles), so it matches the landing page's look without a design discussion.
---

# Building FIGGO's UI

1. **Read `frontend/DESIGN.md` in full before writing any UI code.** It is the source of
   truth for the look: colours (tokens only), type, the shared parts to build from, the four
   screen patterns, states, words, dark theme, phones and accessibility.
2. **Open the closest existing screen it names and copy its structure** (list:
   `ProductsPage.tsx`; detail: `ProductPage.tsx`; form: `ProductFormPage.tsx`; dashboard:
   `InsightsPage.tsx`). Reuse the parts in `src/components/app/page.tsx` and
   `src/components/ui/`; never restyle them inside a feature.
3. **Don't invent the design.** If the guide doesn't cover something, pick the nearest
   existing pattern, and list the gap in your summary and the pull request so Kalam can add
   it to the guide. Don't add a component library, a new styling approach or new colours.
4. **Check it in the browser, not only in tests**: light and dark (the moon in the
   sidebar), 390px and 1440px wide, and the loading, empty, failure and success states.
   Then `npm test`, `npm run lint` (no warnings), `npx tsc -b` and `npm run build` in
   `frontend/`.
5. **Finish with the guide's checklist** (DESIGN.md, section 12), and say which items you
   could not check.

The front end is Kalam's area. A change to the shared parts, the theme in `src/index.css`,
the frame (`components/AppLayout.tsx`) or this guide is raised with him in the pull request,
not decided alone.
