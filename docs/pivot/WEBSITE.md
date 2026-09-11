# Website Build Spec — Pivot Product

**Purpose:** everything needed to build the marketing site, in one file. Copy the content
blocks verbatim. Build the sections in the order given.

**Brand name:** written throughout as **Kerb**. It is a placeholder — find-and-replace it
with the final name before building. (Alternatives considered: Shopfront, Frontdesk, Kerbside.
Australian spelling "kerb", not "curb".)

**Domain of the product:** AI marketing automation for Australian small businesses.

> ⚠ **Do not invent testimonials, logos, customer counts, or results.** There are no customers
> yet. Fabricated social proof on a live site is a legal and reputational problem, and it is
> trivially caught. §7 gives an honest alternative that converts better at this stage anyway.

---

## 0. Tech and setup

**Stack:** plain HTML + Tailwind (CDN) is enough. No framework needed — this is a marketing
page, not an app. If a framework is wanted, Next.js static export.

**Single page**, anchor-scrolled. Separate pages only for Privacy and Terms.

**Must have:**
- Mobile-first. Over half of small business owners will open this on a phone.
- Fast. No heavy video on the hero. Target under 2s load on 4G.
- One conversion goal: **book a demo call**. Every CTA points to the same place.
- Cookie/analytics banner only if analytics are actually added.

**Fonts:** headings in a warm geometric sans, body in a neutral sans.
Recommended: **Bricolage Grotesque** or **Outfit** for headings, **Inter** for body.
Both on Google Fonts.

**Colour palette** — deliberately not the usual purple-gradient SaaS look. Small business
owners distrust it.

```
--ink        #14181F   near-black, body text and headings
--paper      #FBFAF7   warm off-white, page background
--surface    #FFFFFF   cards
--brand      #1F6F5C   deep eucalyptus green — primary buttons, links
--brand-soft #E8F2EE   tinted backgrounds for alternating sections
--accent     #E87A3C   warm orange — used sparingly, for highlights only
--muted      #6B7280   secondary text
--line       #E5E3DE   borders
```

**Spacing:** generous. Section padding 96px desktop / 56px mobile. Max content width 1120px.

**Tone of voice for all copy:**
- Plain Australian English. No jargon, no "leverage", no "supercharge", no "10x".
- Short sentences. Speak to a person who is busy and not technical.
- Never claim results we cannot back up. No "increase revenue by 300%".

---

## 1. Navigation

Sticky, transparent over hero, solid white on scroll.

```
Left:   Kerb  (wordmark, text is fine, no logo needed yet)
Middle: How it works · What you get · Pricing · FAQ
Right:  [Book a demo]  ← brand green button
```

Mobile: hamburger, full-screen overlay menu.

---

## 2. Hero

Full width, `--paper` background. Text left, visual right on desktop; stacked on mobile.

**Eyebrow** (small, uppercase, `--muted`, letter-spaced):
```
For Australian small businesses
```

**Headline** (H1, 56px desktop / 36px mobile, tight leading):
```
Your marketing, handled.
Without hiring anyone.
```

**Subhead** (20px, `--muted`, max 520px wide):
```
Kerb writes your posts, replies to your reviews, answers your missed calls and keeps your
Google listing current — automatically. You approve, we do the rest.
```

**CTA row:**
```
[Book a 15-minute demo]   ← primary, brand green, large
 See how it works →       ← text link, scrolls to §4
```

**Trust line** (14px, `--muted`, under the buttons):
```
Built in Australia · Priced in AUD · Proper tax invoice, GST included
```

**Hero visual:** a clean mockup of the dashboard — a content calendar with three scheduled
posts and one review reply awaiting approval. Do **not** use a generic stock photo of people
high-fiving. If no mockup exists yet, use a simple illustrated device frame with the calendar
drawn in CSS.

---

## 3. Problem

Background `--brand-soft`. Centred, narrow column.

**Section heading:**
```
You didn't start a business to write Instagram captions.
```

**Body:**
```
Most small businesses in Australia have no marketing person. So it gets done at 10pm, or it
doesn't get done at all. The Google listing still shows last year's hours. Reviews sit unanswered.
Someone rings while you're with a customer and you never hear from them again.

None of that is a strategy problem. It's a nobody-has-time problem.
```

**Three stat-style cards** — each an honest statement, not a fabricated statistic:

```
Card 1
  Missed calls
  A call you don't answer is a customer who rings the next business on the list.

Card 2
  Dead profiles
  An out-of-date Google listing costs you local search before anyone reaches your website.

Card 3
  Silent reviews
  Unanswered reviews — good and bad — tell the next person nobody's home.
```

> **Build note:** do not put invented numbers on these cards. No "78% of customers…" unless a
> real, citable source is added and linked.

---

## 4. How it works

White background. Three steps, horizontal on desktop, stacked on mobile. Numbered.

**Section heading:**
```
Set up once. Then it runs.
```

**Step 1**
```
Tell us about your business
Ten minutes, once. Your services, your area, your hours, your tone. That's the whole setup.
```

**Step 2**
```
We prepare everything
Posts, captions, review replies, follow-up messages — all written for your business, ready
each week.
```

**Step 3**
```
You approve. We publish.
Tap approve on your phone. Everything goes out on schedule. Change anything you don't like.
```

**Closing line under the three steps** (centred, `--muted`):
```
Nothing goes out without your say-so.
```

> **Build note:** that last line matters. Loss of control is the single biggest objection to
> AI marketing tools. Keep it prominent.

---

## 5. What you get

Background `--paper`. A grid of feature cards — 2 columns desktop, 1 mobile. Each card: small
icon, bold title, two-line description.

**Section heading:**
```
Everything a marketing person would do. Except the hiring.
```

```
1. Never miss a lead
   Missed a call? They get a text straight away asking how you can help. You pick it up when
   you're free.

2. A month of content, ready to go
   Posts and captions written for your business, scheduled across the month. Approve them in
   one sitting.

3. Snap it, post it
   Take a photo of the job, the dish, the finished room. We write the caption and post it.

4. Reviews, answered
   Every review gets a reply drafted for you. Anything under three stars pings you straight away.

5. Your Google listing, kept alive
   Hours, photos, updates and questions — maintained weekly, so you show up in local searches.

6. One inbox
   Instagram, Facebook, SMS and email in one place. Nothing gets lost in DMs again.

7. Follow-ups that actually happen
   New enquiry gets a reply, a reminder, and a nudge — without you remembering to send it.

8. A monthly plain-English report
   What went out, what came in, what it led to. One page, no dashboards to learn.
```

> **Build note:** cards 1, 4 and 5 are the strongest. If the grid needs trimming for a first
> version, keep those three plus card 2.

---

## 6. Who it's for

White background. Horizontal scrolling chips or a simple row of labelled tiles.

**Section heading:**
```
Built for businesses with more customers than staff.
```

```
Trades and home services   ·   Cafés and restaurants   ·   Salons and beauty
Real estate   ·   Allied health and clinics   ·   Gyms and studios
Professional services   ·   Retail
```

**Line underneath:**
```
If you've got between one and twenty people and no marketing department, this is for you.
```

> ⚠ **Compliance note for the build:** if "Allied health and clinics" stays on the list, the
> review-request feature must be excluded or altered for those customers. AHPRA restricts the
> use of testimonials in advertising for registered health practitioners. Do not advertise
> review generation to health businesses. Safest first version: drop health from this list.

---

## 7. Instead of testimonials (read this)

There are no customers yet, so there is nothing honest to put in a testimonial section.
**Leave it out entirely** rather than faking it. Two options that work better right now:

**Option A — Founder note.** A short signed paragraph with a real photo and real names.

```
Why we built this

We kept meeting business owners doing their own marketing at 10pm, badly, because the
alternative was a $3,000-a-month agency. That's the gap. Kerb does the work an agency would
do, at a price a two-person business can actually justify.

— [Founder names], Sydney
```

**Option B — Early access framing.** Honest about stage, creates urgency.

```
We're onboarding our first businesses now

We're taking on a small number of foundation customers at a reduced rate, in exchange for
honest feedback. You'll have direct access to the people building it.

[Apply for early access]
```

Use **Option B** if the site goes live before there are customers. Swap to real testimonials
the moment there are some — with written permission and real names.

---

## 8. Pricing

Background `--brand-soft`. Three cards, middle one raised and marked "Most popular".

**Section heading:**
```
Simple pricing. No lock-in contract.
```

**Subhead:**
```
Per business, not per user. All prices in AUD and exclude GST.
```

```
┌─ STARTER ──────────────┐  ┌─ GROWTH ───────────────┐  ┌─ FULL SERVICE ─────────┐
│ $199 /month            │  │ $399 /month            │  │ $799 /month            │
│                        │  │ MOST POPULAR           │  │                        │
│ For getting online     │  │ For getting found      │  │ For growing fast       │
│ properly               │  │                        │  │                        │
│                        │  │ Everything in Starter, │  │ Everything in Growth,  │
│ · Content calendar     │  │ plus:                  │  │ plus:                  │
│ · AI captions & posts  │  │ · Missed-call text-back│  │ · Meta & Google Ads    │
│ · Review replies       │  │ · One unified inbox    │  │   managed for you      │
│ · Google listing kept  │  │ · Follow-up sequences  │  │ · Landing pages        │
│   current              │  │ · Snap-it-post-it      │  │ · Priority support     │
│ · Monthly report       │  │ · Review requests      │  │ · Ad spend billed      │
│                        │  │                        │  │   separately           │
│ [Book a demo]          │  │ [Book a demo]          │  │ [Book a demo]          │
└────────────────────────┘  └────────────────────────┘  └────────────────────────┘
```

**Line under the cards:**
```
Cancel any time. Australian company, AUD billing, proper tax invoice you can claim on your BAS.
```

> **Build notes:**
> - Prices are a starting position, not validated. Confirm before the site goes live.
> - "Ad spend billed separately" must stay on the top tier. Never imply ad budget is included.
> - The BAS line is a genuine differentiator against US tools — keep it.

---

## 9. FAQ

White background. Accordion, closed by default.

```
Q: Do I have to approve everything, or does it just post on its own?
A: Your choice. Most people approve a month of content in one sitting, then leave it. You can
   also switch on full auto once you trust it.

Q: What if the AI writes something that doesn't sound like me?
A: Edit it, and it learns. You set the tone during setup, and nothing publishes without your
   approval unless you turn that on.

Q: Do I need to be on Instagram already?
A: No. We'll set up what you're missing, including your Google Business Profile.

Q: Is this locked into a contract?
A: No. Monthly, cancel any time.

Q: Who owns the content and the accounts?
A: You do. All of it. If you leave, your accounts and content stay yours.

Q: Do you handle my ad budget?
A: On Full Service we manage the campaigns. The ad spend itself is billed to you directly by
   Google and Meta — we never take a cut of it.

Q: Is my customer data kept in Australia?
A: [ANSWER THIS HONESTLY BEFORE LAUNCH — the current database region is ap-south-1, Mumbai.
   Either move it to Sydney or state the actual location. Do not claim Australian hosting
   unless it is true.]
```

> ⚠ **The last question is not optional.** Australian small businesses ask it, and the Privacy
> Act makes a wrong answer a real problem. Resolve it before the site is live.

---

## 10. Final CTA

Full-width band, `--ink` background, white text, centred.

**Heading:**
```
Fifteen minutes to see if it fits.
```

**Body:**
```
No pitch deck, no obligation. We'll show you exactly what your first month of content would
look like, using your actual business.
```

**Button:** `[Book a demo]` — white button, brand green text.

**Under it:**
```
Or email us: hello@[domain]
```

> **Build note:** "we'll show you your actual first month of content" is the strongest thing on
> this page. It is a free, personalised, obviously valuable demo. Make sure it is genuinely
> delivered on the call — it converts far better than a feature walkthrough.

---

## 11. Footer

`--paper` background, small text.

```
Kerb
AI marketing automation for Australian small businesses.

Product        Company        Legal
How it works   About          Privacy Policy
Pricing        Contact        Terms of Service
FAQ

[ABN: ____]  ·  © 2026 [Company name] Pty Ltd  ·  Made in Sydney
```

---

## 12. Build checklist

- [ ] Find-replace **Kerb** with the real brand name
- [ ] Register the domain, set up `hello@` email
- [ ] Booking link wired to Calendly / Cal.com — every CTA points to it
- [ ] Mobile tested on a real phone, not just a browser resize
- [ ] Privacy Policy and Terms written (needed before collecting any details)
- [ ] ABN added to the footer
- [ ] Data-residency FAQ answered truthfully
- [ ] Health vertical removed from §6, or review features excluded for it
- [ ] Pricing confirmed
- [ ] No fabricated testimonials, logos, or statistics anywhere
- [ ] Analytics added (Plausible or GA4) and cookie notice if required
- [ ] OG image and meta description set for link previews

---

## 13. Assets needed

| Asset | Notes |
|---|---|
| Dashboard mockup | Hero image. Content calendar + one review reply pending approval. |
| 8 feature icons | Simple line icons. Lucide or Phosphor, brand green. |
| Founder photo | Only if using §7 Option A. Must be real. |
| Favicon + OG image | 1200×630 for link previews. |
| Logo wordmark | Text-only is fine for v1. Don't block launch on a logo. |
