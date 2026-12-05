# How FIGGO works (for the team testing it)

This note covers what happens when you use FIGGO, where everything is kept, and what to
watch for while 3 or 4 of us test the same deployment with separate accounts. Last updated
5 Dec 2026.

## The pieces

| Piece | What it is | Where it runs |
|---|---|---|
| Frontend | React app (Vite), in `frontend/` | Vercel, the `frontend` service |
| Backend | Python API (FastAPI), in `backend/`, every URL under `/api/...` | Vercel, the `backend` service (Sydney region) |
| Database | Postgres, everything in the `figgo` schema | Supabase |
| Files | Photos, made pictures and reels, post copies, in the private bucket `figgo-files` | Supabase Storage |
| Accounts | Sign-up, log-in, passwords | Supabase Auth |
| Text AI | The chat assistant, prompt writing, "Enhance with AI" listing copy | OpenAI (`gpt-5.4-mini`) |
| Pictures | Made pictures | OpenAI (`gpt-image-2.5-flare`, medium quality) |
| Reels | Made product reels (720p, with sound) | Runware (Seedance 2.5 Flash) |
| Posting | Linking Instagram and Facebook, and publishing | Zernio |

`vercel.json` sends `/api/...` to the backend and everything else to the frontend, so the
browser only ever talks to one address. There is no background worker: anything slow (making
a reel) moves forward each time the page asks for progress, every 4 seconds.

## Accounts and sessions

- **Signing up and logging in** go through our own `/api/auth/...` routes, which call
  Supabase Auth. Supabase keeps the passwords; we never see or store one.
- **The session** is two cookies the browser can't read from scripts (httpOnly):
  `figgo_session` (Supabase's access token, about an hour) and `figgo_refresh` (trades in for
  a new one). The backend renews an expired session by itself, so you stay logged in. Logging
  out removes both cookies.
- **Every API call** checks the cookie and works out who you are (`current_user` in
  `app.py`). No cookie or a dead one means "Log in first".

## Users and businesses

- **Everything belongs to a business, not to a person.** After your first log-in, the
  `/setup` page asks for your business's name and kind. That creates a row in
  `figgo.businesses` and links you to it in `figgo.business_members`.
- **One person, one business**, for now. Each tester signs up with their own email and gets
  their own business.
- **Businesses can't see each other.** Every database query names the business, and the
  database itself refuses links across businesses. Your products, photos, plans, made
  pictures, chats, posts and linked Instagram are invisible to the other testers.
- Files in storage are private. The app shows them through the backend, and a reel through
  a signed link that expires after an hour.

## Where things are kept

| What | Table (`figgo.` schema) | Files (`figgo-files` bucket) |
|---|---|---|
| Your business, who belongs to it | `businesses`, `business_members` | |
| Linked Instagram / Facebook | `channel_connections` (the handle only; Zernio keeps the sign-in) | |
| Products and their listing copy | `products` | |
| Product photos | `product_photos` | `<business>/<product>/<photo>.jpg` |
| What to make (pictures, reel) | `listing_requests` | |
| Chats with the assistant | `agent_sessions` (the whole conversation, and the tokens used) | |
| Prompts, and the pictures and reels made | `agent_outputs` | `<business>/<product>/generated/<id>.png` or `.mp4` |
| Monthly credits used | `agent_credit_use` | |
| Posts and where they went | `posts`, `post_publications` | `<business>/posts/<post>.jpg` or `.mp4` |

The database changes are the numbered files in `backend/migrations/`, applied in order;
`figgo.schema_migrations` records which have run.

## The assistant and making pictures

On a product's page:

1. **Plan with FIGGO (the chat).** You say what you want ("Christmas on Instagram"). The
   assistant reads the product (`get_context`), asks a question or two, then saves a plan
   (`save_request`). A card in the chat shows exactly what it saved. It **can't** make,
   approve or post anything. You can also skip the chat and choose with the **Add product**
   steps: both save the same plan.
2. **Write the prompts (free).** In **Pictures and reel**, FIGGO writes the prompt for each
   picture and the reel. It searches our prompt library for the closest examples, then the
   text AI writes a scene for your product from them, with FIGGO's rules added (your real
   product, no invented claims, no people, no music). Nothing is made yet.
3. **Check, edit and choose.** The plan shows one card per picture and the reel. Edit a
   card in place (style, wishes, logo; the reel's length and shape), remove it, or add
   another; only an edited card's prompt needs writing again. Tick **Make this one** on the
   ones to make. Not happy with a prompt? **Write it again**, saying what should be
   different. Only that prompt changes.
4. **Make.** Only the ticked ones are made, and they use credits. A picture takes about 15
   seconds; a reel a minute or two.
5. **Make it again.** Under a finished picture or reel, say what to change and a new prompt
   is written for you to check. The first one is kept.
6. **Post it.** Under a finished picture or reel, this starts a post with it.

**Monthly credits, per business:** 20 pictures and 40 seconds of reel a month. They start
again on the 1st (Sydney time). A reel uses one credit per second (5, 6, 8 or 10 seconds).
Anything that fails gets its credits back. Deleting a product doesn't give credits back.
The numbers are `MONTHLY_PICTURES` and `MONTHLY_REEL_SECONDS` in the backend's settings.
At most, a business's month costs about US$7.30 (US$0.06 a picture, US$0.15 a second of
reel).

## Posting

- **Link your Instagram** under **Linked accounts**. Instagram's own page opens (through
  Zernio); FIGGO never sees your password. It must be an Instagram **business or creator**
  account. Each business gets its own folder ("profile") at Zernio.
- **A post** starts as a draft with your product's saved listing as the caption. You can
  edit it, then **Approve** it, then **Publish** it. A picture is posted as a JPEG. A reel
  goes out as an Instagram Reel.
- **Real posting or practice:** with `PUBLISHER=zernio` the post really goes to Instagram.
  Without it, every step works but nothing leaves FIGGO, and the post is marked
  "practice". **Check which one the deployment uses before you publish.**

## Deploying to Vercel

The Vercel project needs these settings (Settings → Environment Variables), the same as
`backend/.env`. **Never commit `.env` files.**

- Supabase: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`
- `APP_URL`: the deployment's address (used in confirmation emails)
- Text AI: `AGENT_LLM_API_KEY` (the OpenAI key), `AGENT_LLM_MODEL=gpt-5.4-mini`, and
  `AGENT_LLM_BASE_URL` left empty
- Making: `OPENAI_API_KEY`, `RUNWARE_API_KEY`, `AGENT_IMAGE_TOOL=openai`, `AGENT_VIDEO_TOOL=runware`
- Posting: `ZERNIO_API_KEY`, `ZERNIO_ALLOW_PROFILE_CREATE=1`, and `PUBLISHER=zernio` for
  real posting
- Optional: `MONTHLY_PICTURES`, `MONTHLY_REEL_SECONDS` (defaults 20 and 40)

Before the first deploy of this branch, the database needs migrations up to
`013_agent_credits.sql`.

## Things to know while testing

- **Everyone shares the same keys and bills.** Credits cap each business. Four testers
  can use at most about US$30 a month between them.
- **Making needs the page open.** If you close the tab while a reel is being made, it
  carries on from where it was when you come back.
- **Delete a product** at the bottom of its page. It's refused while something is being
  made or posted for it. Posts already on Instagram stay there.
- **If something says "isn't set up on this server"**, a setting above is missing on that
  deployment.
