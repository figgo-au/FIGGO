# FIGGO design guide

How every FIGGO screen looks and behaves. Read it before building or changing any screen,
so a new feature matches the rest of the app without a design discussion. It describes what
is in the code: if the code and this guide disagree, say so in your pull request rather than
quietly following either.

Claude Code loads this through the `figgo-ui` skill (`.claude/skills/figgo-ui/SKILL.md`)
whenever it is asked to build UI. People can read it the same way.

**The look in one line:** "FIGGO Pro" (Kalam, 9 Dec 2026; the design lab's direction D).
Crisp cool-grey page, white cards set apart by a border, tight corners, deep-green
buttons, Poppins page titles, Inter for everything else, leaf and fig as accents. Calm,
precise, plain-spoken. It replaced the cream theme everywhere, the website included.

**Phones first.** Most owners will use FIGGO on a phone (Kalam, 7 Nov). Design every
screen at 360px wide first, then make it use the room on tablets and desktops.

Owner: Kalam (UI and the whole front end). The brand colours and fonts are Sadaf's brand
sheet (1 Nov 2026).

---

## 1. The rules that matter most

1. **Build from the parts in section 5.** Don't restyle a button, card, field or message
   inside a feature. If something is missing, add it to the shared parts and say so in the
   pull request.
2. **Colours only through tokens** (`bg-primary`, `text-muted-foreground`, `bg-leaf-soft`).
   Never a hex value, `bg-white`, `text-gray-500` or `bg-[#...]` in a component. Tokens are
   what make dark mode work.
3. **Every screen works in light and dark, from a 320px phone to a 1920px screen.** Check
   them (section 10) before the pull request.
4. **Every screen handles loading, empty, failure and success.** Section 7 has the pattern
   and the words for each.
5. **The words follow section 8.** FIGGO is in capitals. Say "businesses in Australia". No
   invented figures: an unknown number shows as "—", never 0.

---

## 2. Colours

All in `src/index.css`. Use the Tailwind name in the first column.

| Token | Light | What it is for | Never for |
|---|---|---|---|
| `background` | cool grey `#f6f7f8` | the page | cards |
| `foreground` | `#111a17` | body text, headings | |
| `card` | white | cards, panels, inputs, the sidebar | the page |
| `primary` / `primary-foreground` | deep green `#0e4d3c` / white | the one main button on a screen, links, the selected option | large areas of text |
| `muted` / `muted-foreground` | `#f0f2f3` / `#5a6461` | quiet backgrounds (tiles inside cards); secondary text, hints, labels | the main text of a screen |
| `border` / `input` | `#e3e6e8` / `#d2d7da` | card edges; field edges | |
| `leaf-ink` | `#3f6e45` | good news in text: "In stock", "Linked", tick icons; the menu's current page | |
| `leaf` | `#78a77a` | shapes only: icons on green, glows, decoration | **text** (too light) |
| `leaf-soft` | `#e8f1ea` | background of a good-news pill, an icon tile, an info box, the menu's current page | |
| `fig` / `fig-soft` | plum `#8a3b6a` / `#f4e8ee` | attention without alarm: "Coming soon", "Demo", "Out of stock", "Draft" | errors |
| `destructive` / `error-soft` | red `#b42318` / `#fdecea` | something failed or must be fixed | anything that isn't a problem |
| `chart-1` / `grid` | green `#3f8a5c` / `#eef0f1` (dark: `#5fa86d` / `#222426`) | the bars of a chart (one series per chart, so one colour); its grid lines | text; a second series (platforms are never added together: one chart each) |

Contrast was checked for every text pair in both themes (4.5:1 is the minimum for text;
numbers are in the comments in `index.css`). If you add a token, check its contrast and
write the number next to it.

On a deep-green background, text is `primary-foreground` at 70% or more
(`text-primary-foreground/80`). At 60% it fails the contrast minimum.

## 3. Type, shape and space

- **Fonts.** A page's title (`h1`) is Poppins automatically; section and card headings
  (`h2`, `h3`) are Inter, smaller and denser. For a Poppins figure or a big website heading,
  use `font-display` (the landing page's headings ask for it).
- **Sizes.** Screen title `text-2xl sm:text-[28px] font-bold` (PageHeader does this). Panel
  title `text-[15px] font-semibold`. Body `text-base`. Hints and secondary text
  `text-sm text-muted-foreground`. Eyebrow: `text-sm font-medium text-muted-foreground`
  (a quiet word saying where the screen sits). Menu group labels:
  `text-[11px] font-semibold uppercase tracking-[0.08em] text-muted-foreground`.
- **Corners.** Fields and small controls `rounded-md` (6px). Buttons, cards, panels and
  tiles `rounded-lg` (8px). Large website panels `rounded-xl`. Pills `rounded-md`; avatars
  and progress bars `rounded-full`. Tailwind's `rounded-2xl`/`-3xl`/`-4xl` are tightened in
  `index.css` so older screens follow; don't use them in new code.
- **Shadows.** Cards have a border and no shadow. `shadow-lift` only for something that
  floats (a menu, a sheet, a picture in front of another); `shadow-soft` is a faint line.
- **Space.** Screen content sits in the frame's `max-w-6xl` column. A form or detail screen
  narrows itself to `mx-auto max-w-3xl`. Panels are `space-y-6` apart; fields `space-y-5`.
  Card padding `p-4 sm:p-5` (Panel does this).
- **Icons.** `lucide-react`, `size-4` beside text, `size-5` in an IconTile. Decorative
  icons get `aria-hidden="true"`.

## 4. Dark theme

The app behind login has Light, Dark and Match device (`src/lib/theme.ts`; the switch is at
the bottom of the sidebar on desktops, and in the account sheet on phones: tap the round
initial at the top right). The landing, Loss Calculator, sign-up, log-in and set-up pages
always stay light: they are the brand's first impression.

Dark is **charcoal, not green**: neutral greys for the page (`#111213`), cards (`#18191b`)
and lines, near-white text, and green and fig only as lightened accents. It
works by redefining the same tokens under `.dark` in `index.css`, so a component that uses
only tokens is already right in dark. The usual reasons something looks wrong in dark:

- a hard-coded colour (`bg-white`, a hex value): use `bg-card`;
- `text-leaf` used for text: use `text-leaf-ink`;
- `bg-primary` used as a large surface: in dark, primary is light leaf (so buttons stay
  visible), so a big `bg-primary` block turns into a bright green slab. Large surfaces are
  `bg-card`, `bg-muted` or `bg-leaf-soft`; primary is for buttons and small accents;
- a logo or image drawn for light backgrounds: the `Logo` component already switches to the
  cream-lettered wordmark in dark; any other image needs the same treatment.

To check dark: on a desktop, the moon at the bottom of the sidebar; on a phone, the initial
at the top right, then Dark.

## 5. The parts

Use these, in this order of preference. All paths are under `src/`.

| Part | File | Use it for |
|---|---|---|
| `AppLayout` | `components/AppLayout.tsx` | The frame of every screen behind login: on phones and tablets a top bar and a bottom tab bar, on desktops a white sidebar (menu in groups, pictures left this month, theme, account); the account sheet; login check, business check, theme. A layout route in `App.tsx`: it stays on screen while the page inside it changes, and fetches the business once. Pages never render it themselves. |
| `useLoad()` | `components/app/useLoad.ts` | Load one thing for a screen or a panel: loading, ready or failed, with retry. Give each panel its own, so one slow source never blanks the screen (Home does this). |
| `useBusiness()` | `components/app/useBusiness.ts` | The logged-in person's business, in any page inside the frame. Never fetch `/api/business` in a page. |
| `NAV`, `APP_HOME` | `config/nav.ts` | The menu, in groups (Content, Results, Settings). A new screen in the menu is one line here; it appears in the sidebar and the bottom tab bar (past 5 entries, the tab bar's last tab becomes "More"). |
| `PageHeader` | `components/app/page.tsx` | The top of every screen: optional back link and eyebrow, title, one line of intro, the main action on the right. |
| `BackLink` | same | "← Listings" above a detail or form screen (PageHeader's `back` uses it). |
| `Panel` | same | A white card section with an optional title, description and actions. Most of a screen is Panels. |
| `IconTile` | same | The rounded icon square (leaf, or fig for attention). |
| `EmptyState` | same | Nothing here yet: icon, title, one sentence, the one action that fills it. |
| `Loading` | same | Loading: a sentence with a spinner, and optional grey placeholder cards. |
| `Notice` | same | A message box: `problem` (red, with "Try again" when you pass `onRetry`), `info` (leaf), `attention` (fig). |
| `StatTile` | same | One number with its label, Poppins figure. Inside a `<dl>`. |
| `Button` | `components/ui/button.tsx` | Every button. Variants: `default` (the main action, one per screen or panel), `outline` (other actions), `ghost` (Cancel, icon buttons), `link` (text actions like "Add a point"), `destructive` (removing for good). Sizes: `sm`, `default`, `lg` (a form's submit, the hero). |
| `buttonVariants` | `components/ui/button-variants.ts` | The same look on a `<Link>` or a `<label>` (a file picker): `className={buttonVariants({ variant: 'outline' })}`. |
| `Pill` | `components/ui/pill.tsx` | A status. Tone says the meaning: `good`, `attention`, `neutral`, `problem`. The words must say the status on their own. |
| `Input` | `components/ui/input.tsx` | Text fields. |
| `FormField`, `selectClass`, `textareaClass` | `components/FormField.tsx` | A labelled field with its hint or error; the matching look for `<select>` and `<textarea>`. |
| `PasswordInput` | `components/PasswordInput.tsx` | Passwords, with show/hide. |
| `Logo` | `components/brand/Logo.tsx` | The logo, from `config/brand.ts`. Never an `<img>` of the logo by hand. |
| `AuthFrame` | `pages/auth/AuthFrame.tsx` | Account screens outside the app (sign up, log in, set up): form left, a white panel with example cards right. |
| `ViewsChart`, `ViewToggle` | `components/insights/ViewsChart.tsx` | A bar chart of one series by day or week, with a tooltip (mouse and arrow keys) and a table view of the same numbers. Hand-drawn SVG: no chart library. |
| `PublicPage` | `components/landing/PublicPage.tsx` | The website's pages (landing, Loss Calculator): the header, the footer, and scrolling to a `/#section` link. |

Don't add a component library or a new styling approach; ask Kalam first.

## 6. Screen patterns

Copy the closest one. Each is how the existing screens are built, so look at the named file
for a full example.

**A list screen** (`pages/products/ProductsPage.tsx`):

```tsx
// The frame (sidebar, tab bar, login check) comes from App.tsx, not from the page. A screen
// that needs the business calls useBusiness() (see ProductFormPage.tsx).
export function ThingsPage() {
  return <Things />
}

function Things() {
  // load: { kind: 'loading' } | { kind: 'failed'; message } | { kind: 'ready'; things }
  const add = <Link to="/things/new" className={buttonVariants()}><Plus aria-hidden="true" />Add a thing</Link>
  return (
    <>
      <PageHeader title="Things" description="One plain sentence: what this screen is for." actions={hasThings && add} />
      {load.kind === 'loading' && <Loading label="Loading your things…" cards={3} />}
      {load.kind === 'failed' && <Notice onRetry={retry}>{load.message}</Notice>}
      {load.kind === 'ready' && !load.things.length && (
        <EmptyState icon={Package} title="No things yet" action={add}>What adding one does for them.</EmptyState>
      )}
      {hasThings && <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">…cards…</ul>}
    </>
  )
}
```

A card in a list: the whole card is the link. On phones it is a row (a small square photo
on the left, the words beside it); from `sm` (640px) it is a card in a grid with the photo
across the top. See `ProductCard` in `ProductsPage.tsx`: `rounded-3xl border bg-card
shadow-soft`, name in `font-display font-semibold`.

**A detail screen** (`pages/products/ProductPage.tsx`): `mx-auto max-w-3xl`; PageHeader with
`back`, the category as `eyebrow`, an `outline` Edit button in `actions`; then Panels,
`space-y-6`.

**A form screen** (`pages/products/ProductFormPage.tsx`): `<form className="mx-auto max-w-3xl
space-y-6">`; PageHeader with `back`; a `Notice` for the form's error; one Panel per group of
fields; at the end the submit as `<Button size="lg">` and Cancel as a ghost `lg` link. Errors
show after the first submit, the first wrong field gets focus, and the button says what it
is doing ("Saving…") and can't be pressed twice.

**A dashboard screen** (`pages/insights/InsightsPage.tsx`): PageHeader (a title may colour
one or two words `text-leaf-ink` and `text-fig`, like the landing page's headline); cards in
`grid gap-6 lg:grid-cols-2`; numbers as `StatTile`s in a `<dl>`; a soft `bg-leaf-soft`
`rounded-3xl` band for a summary.

## 7. States

| State | Show | Words |
|---|---|---|
| Loading | `Loading` with a label; placeholder cards if cards are coming | "Loading your listings…": say what. Nothing else on the screen moves. |
| Empty | `EmptyState` | Title "No listings yet"; one sentence on what adding one does; the action. Never a blank screen. |
| Failed to load | `Notice` with `onRetry` | The server's message if it has one; otherwise "Couldn't reach FIGGO. Check your internet connection and try again." |
| An action failed | `Notice` next to the action | What failed and what to do. Keep what they typed. |
| Working | the button's own label ("Saving…"), disabled | |
| Done | move to the result, or update in place | No "Success!" pop-ups. |
| Needs care | `Notice tone="attention"` | For example, AI wrote something: "Check it before saving." |
| Not available yet | don't show the screen or the menu entry | No "coming soon" screens inside the app. |

Before anything is published, sent, or deleted for good, the owner confirms, and the screen
says exactly what will happen.

## 8. Words

- **FIGGO** in capitals, always. Say "businesses in Australia", never "small businesses".
- **Listing**, never "product", for what a business sells (a product or a service; Kalam,
  8 Dec 2026). Its AI-written tagline, description and highlights are its **write-up**.
  Only the screens changed: the code, the API (`/api/products`) and the `products` table
  keep "product", and the pages moved to `/listings` (old `/products` links redirect).
- Plain, warm, short. Write to the owner as "you". Australian spelling (colour, organise).
- Buttons say what happens, in sentence case: "Add listing", "Save changes", "Link
  Instagram". Not "Submit" or "OK".
- **No invented figures**: no price, percentage, count or result the business didn't give
  or the platform didn't report. Unknown is "—", never 0. Prices are shown exactly as the
  owner wrote them.
- Example content on a screen is labelled "Example" (see `components/landing/HeroPreview.tsx`).
- AI-written text is always shown to the owner to check before it is saved or posted.

## 9. Movement

- Screens fade up as you move to them (the frame does this). Cards may lift 4px on hover.
- Floating, drifting and scrolling decorations are for the landing page only.
- Every animation stops under the device's "reduce motion" setting (`index.css` handles
  the classes in it). New keyframes go in `index.css` next to the others, inside that rule.

## 10. Phones, tablets, keyboards, screen readers

- **Phones first.** Write the phone layout as the plain classes, and add `sm:` (640px),
  `lg:` (1024px) for more room. Never the other way round.
- **Sizes to check:** 320 and 360 (small phones), 390 and 430 (iPhones), 768 and 1024
  (tablets, both ways up), 1280, 1440 and 1920 (computers). No sideways scrolling at any of
  them, ever.
- **The frame below 1024px** is a top bar and a bottom tab bar; the frame keeps your screen
  clear of both (and of the iPhone's home bar). Don't add anything fixed to the bottom of a
  screen: it would sit on the tab bar.
- **On phones:** one column; lists are rows, not big cards; a screen's main action and a
  form's buttons are full width (PageHeader and the form pattern do this); rows of fields
  stack (see the Details rows in `ProductFormPage.tsx`).
- Touch targets are at least 44px (Button and Input grow on touch screens by themselves;
  the tab bar's tabs are 56px). Nothing depends on hover.
- Every field has a visible label. Errors are linked to their field (`aria-describedby`;
  FormField and `describedBy` in `lib/forms.ts` do it).
- Every icon-only button has `aria-label`. Status changes that matter use `role="status"`
  or `role="alert"` (Notice does this).
- The keyboard can reach everything, and you can see where it is (the green focus ring).
- Colour is never the only signal: a pill or message says it in words too.

## 11. Adding a screen

1. The page in `src/pages/<area>/<Name>Page.tsx`. It draws only its own content; it never
   renders `AppLayout`.
2. Its route in `src/App.tsx`: behind login, inside the `<Route element={<AppLayout />}>`
   group, which gives it the frame and `useBusiness()`; public pages (landing, sign-up,
   log-in) outside it.
3. Its address in `backend/app.py`'s list of pages (the `@app.get(...)` lines above
   `def page`), or opening it directly gives "not found".
4. If it belongs in the menu: one line in `src/config/nav.ts`, with a `lucide-react` icon.
   Only when the screen works.

## 12. Before the pull request

- [ ] Built only from the parts in section 5; no new colours or one-off styles.
- [ ] Light and dark; every size in section 10 (at least 320, 390, 768, 1024 and 1440); no
      sideways scrolling.
- [ ] Loading, empty, failure and success all seen in the browser, not only in tests.
- [ ] Keyboard only: every action reachable, focus visible.
- [ ] Words checked against section 8.
- [ ] `npm test`, `npm run lint` (no warnings), `npx tsc -b`, `npm run build` all pass.
- [ ] Screenshots of the new screen (light and dark, phone and desktop) in the pull request.
