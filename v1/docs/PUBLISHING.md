# Publishing Layer — Zernio now, our own apps in parallel

**For:** Nikhil and Kalam · **Updated:** 22 September 2026

We tested Zernio against a real Instagram account today and published a live post. This records
what we found, the decision, and the two tracks that run from here.

---

## 1. Decision

**Ship Phase 1 on Zernio. Build our own Meta and Google app access in parallel. Switch before we
have enough customers for a migration to hurt.**

Zernio removes the 2–6 week Meta app review and the 60-day Google Business Profile wait from our
critical path, because they hold the platform apps and our customers authorise *them*. That is the
whole value, and it is worth taking while we have no product.

It is also the whole risk, covered in §6.

---

## 2. What we actually tested

Live Instagram account `caretide123`, Business type, connected through Zernio's dashboard.
Published post: `https://www.instagram.com/p/DdkFr0fEaYt/`

The working flow, four calls, about a second from publish to live:

```
POST /v1/media/presign   {filename, contentType}   -> uploadUrl + publicUrl
PUT  <uploadUrl>         raw bytes                 -> 200
POST /v1/posts           content + mediaItems      -> status "processing"
GET  /v1/posts/{id}      poll                      -> "published" + platformPostUrl
```

`presign` is undocumented as to its body; `{filename, contentType}` works.

### Error quality — good enough to show a customer

```
409  "This exact content is already scheduled, publishing, or was posted to this
      account within the last 24 hours."
     details: { accountId, platform, existingPostId }

400  "Instagram Image 1: Image not found at the provided URL. Please check the
      URL is correct."

400  "Instagram caption is 3000 characters, exceeding the 2200-character limit.
      Please shorten the caption and try again."
     code: INSTAGRAM_CAPTION_TOO_LONG

400  "One or more accounts do not belong to this user"
```

The caption error is the standard: a stable `code` plus a message we could surface verbatim.

**But the envelope is inconsistent.** Only one of four errors carried a `code`. Their docs say
"branch on `code`, not on the message" — we can't, for most errors, so our failure handling has to
string-match, which breaks silently when they reword something. Raised with them.

### Their documented idempotency does not behave as documented

The glossary says the same `x-request-id` within ~5 minutes returns the original post as `200` with
`existingPost`. It does not. Same request id, same content, twice: the second returns **409**, caught
by content-hash dedup rather than the idempotency key.

**Consequence for our worker: treat `409` + `details.existingPostId` as success, not failure.** If we
follow the documented contract and only accept `200`, every retry after a network timeout either
double-posts or marks a good post as failed.

### Things that behaved correctly

- **Timezones.** Sent `2026-10-22T10:00:00` with `Australia/Sydney`, stored `2026-10-21T23:00:00Z`. Correct, daylight saving included.
- **Dedup.** Real content-hash fingerprint per `(platform, account, content+media)`, 24-hour window.

### A shape difference worth knowing

`accountId` is a **string going in, an object coming back** — the response expands it to a nested
object with `platform`, `profileId`, `username`. Parse defensively.

---

## 3. The line: what is ours, what is theirs

The more of Zernio we use, the less "swappable" means anything. Leaving is already painful — OAuth
grants belong to their app, so every customer reconnects no matter what. We should not make it worse
by also rebuilding four subsystems.

**Theirs:** the platform connection, tokens, token refresh, the publish call, platform quirks.

**Ours:** the posts table and its states, the calendar, when things publish, generated content,
business and customer records, media storage.

---

## 4. The decision that removes our biggest risk

**Do not use `scheduledFor`. Our worker holds the calendar and calls `publishNow: true` at the
moment the post is due.**

Zernio's media lands on a `/temp/` path:

```
https://media.zernio.com/temp/1790025031759_vc4fcq3g_retention.png
```

Their docs say uploads "sit in temporary storage for 7 days". Our product is a *monthly* calendar,
so handing them a post scheduled 30 days out with media uploaded today risks every post in the back
three weeks of every month failing.

Driving from our own worker fixes this completely: **we upload to Zernio seconds before publishing,
so the media only has to survive seconds.** The retention question stops mattering.

It also keeps the calendar — which is our product — on our side, and it is how we stay portable.

A control post scheduled for **22 October** is running as an experiment
(`postId 6ab19d4a4dd51fe83c2c9559`). Leave it; it settles the retention question either way.

---

## 5. Track 1 — ship on Zernio

1. **`publisher.py` with one interface**, same pattern as `agent/llm.py`. Two implementations:
   `ZernioPublisher` now, `DirectMetaPublisher` later. Nothing above the interface knows which is running.
2. **One Zernio profile per customer**, created at signup before they connect anything. Store
   `business.zernio_profile_id`. Their `profileId` is the tenant filter across accounts, analytics and
   inbox, and scoped API keys can restrict a key to specific profiles.
3. **Media in our own storage**, public URL passed to Zernio at publish time.
4. **Worker publishes with `publishNow`**, retries on failure, and treats `409 + existingPostId` as
   already-done.
5. **Webhooks** (`post.published`, `post.failed`) for status instead of polling. Delivery is
   at-least-once — dedupe on the event `id`.
6. **Map their errors to ours** in one place, since we have to string-match some of them. One
   function, so when they reword something we fix it once.

## 6. Track 2 — our own app access, running behind it

Nothing here needs the product finished. It is calendar time, so it starts now.

**Blocked on Rahman, and blocking everything below:**
1. Pty Ltd + ABN — Meta business verification needs registration documents
2. Company name — the domain and the Google profile both depend on it
3. Domain (`.com.au` needs an ABN), site live, **privacy policy published** — Meta will not start review without a privacy policy URL

**Meta, once the above exists:**
4. Business Manager account, business verification with documents matching the ABN exactly
5. Create the app, add Instagram and Facebook products
6. Data deletion callback URL — required, easy to forget
7. Request advanced access for `instagram_business_content_publish` and `pages_manage_posts`, with a screencast of the full flow
8. App review, 2–6 weeks. Rejections restart the clock, and first submissions are commonly rejected

**Google, longest lead time:**
9. Create and verify **our own** Google Business Profile — the 60-day clock starts here and nothing shortens it
10. Google Cloud project, then apply for Business Profile API access (14-day review)
11. Watch for the second gate: the Business Profile API can be approved while Account Management API quota stays 0, which blocks `accounts.list`
12. OAuth consent screen verification for the `business.manage` sensitive scope — separate from the API application and can add weeks

**Then:**
13. Implement `DirectMetaPublisher` behind the same interface
14. Migrate customers **while there are few of them**. Every customer reconnects — there is no token
    migration path, on any provider that runs its own apps. At five customers that is five emails; at
    fifty it is a churn event.

---

## 7. What we are accepting

- **Every customer publishes through Zernio's single Meta app.** If Meta restricts it, all of our customers stop at once. Zernio has no business-continuity document — they said so directly rather than inventing one, which we credit, but the risk is unmitigated.
- **No exit without reconnection.** Confirmed by them, and true of any provider running its own apps.
- **The consent screen says Zernio.** Cannot be white-labelled; it is the platform's own screen. `headless=true` brands the selection screens around it, not the consent prompt itself. Our customer sees an unfamiliar Spanish company at the moment they are deciding whether to trust us with their Instagram.
- **Company profile:** ZERNIO SOFTWARE SL, Girona, 8 people, founded 2025, bootstrapped, previously GetLate.

Track 2 exists because of all four.

---

## 8. Open with Zernio

- **Media retention** — does media uploaded today survive a post scheduled 30 days out? Our design avoids depending on the answer, but we should know it.
- **Error `code` coverage** — will it be on every error, or only some?
- **Headless mode** — any cost or tier requirement?
- **Meta app contingency** — they offered to put a teammate on this. Worth taking up.

## 9. Also worth knowing

Their API covers inbox, comments, reviews, DM workflows with human handoff, contacts, broadcasts, SMS
and voice calling — most of Phase 2 and a chunk of Phase 3.

That is an argument for staying, and a reason to hold the line in §3 deliberately while we are only
using the publishing endpoints. It is much easier to keep a boundary than to redraw one.
