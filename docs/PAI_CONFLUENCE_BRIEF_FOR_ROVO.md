# Brief for Rovo: the Confluence page "Pai architecture"

**How to use this file:** give Rovo this whole file and two images from the same folder,
with the request "Create the Confluence page this brief describes":

- `pai-architecture.png`: the **simple diagram** (five steps), for everyone;
- `pai-architecture-detailed.png`: the **detailed diagram**, for the technical team.

Everything Rovo needs is in this file; it doesn't need access to the code.

---

## Part A. Instructions for Rovo

**The page to create:** "Pai architecture: how FIGGO turns one product into a finished
listing".

**Who reads it:** the intern manager and the FIGGO team, including people who don't write
code. Explain technical words the first time they appear, or use plain ones.

**Tone:** clear, plain, confident, short sentences. Australian English spelling (colour,
organise). No marketing language and no exaggeration.

**Structure, in this order:**

1. **Status panel** (an Info panel at the top): "Design, 1 December 2026. Not built yet.
   Owner: Nikhil."
2. **Summary**: three or four sentences, from section B1.
3. **The diagram**: insert `pai-architecture.png` (the simple one) full width, with the
   caption from section B2.
4. **What happens, step by step**: a numbered list of the ten steps in B3, keeping their
   numbers. Under it, add an **Expand** section titled "Detailed diagram (for the technical
   team)", containing `pai-architecture-detailed.png` with the caption from section B2b.
5. **The parts of the system**: a table from B4.
6. **Which AI is called, and when**: the table from B5, then the "not AI" list.
7. **How Pai uses the team's prompt sheet**: B6, as a short numbered list.
8. **Rules that keep it honest**: the table from B7.
9. **Where the data is kept**: the table from B8.
10. **Build plan**: the table from B9.
11. **Open questions**: the list from B10, in a Note panel.
12. **Glossary**: the table from B11.

**Do:**
- Keep every fact exactly as given here: model names, numbers, step order, rules.
- Mark anything under "to confirm" as to confirm.
- Use Confluence tables, numbered lists, and Info and Note panels where they help.

**Don't:**
- Invent prices, timings, model versions, dates or features that aren't in this brief.
- Describe anything as built or live unless this brief says so.
- Add claims about results ("increases sales" and the like).

---

## Part B. The content

### B1. Summary

Pai is FIGGO's master AI agent. A business owner adds a product, with its details, one or
two real photos, and answers to a few short questions. Pai then turns it into a complete
product listing: the listing words, a website thumbnail, an Instagram poster, a sale poster
(only when there is a real offer) and a short intro video. One AI (Claude) acts as the
orchestrator: it reads all the context, chooses tested prompts from the team's prompt
library, and calls specialist AI models as tools: GPT Image 2.6 Sunburst for pictures and
Seedance 2.5 for video. The owner reviews everything, and nothing is posted without their
approval.

### B2. Caption for the simple diagram

"How Pai works, in five steps. You add a product. Pai (FIGGO's AI, Claude) decides what to
make, using the team's prompt library. The AI models make it: GPT Image 2.6 Sunburst for
the pictures, Seedance 2.5 for the intro reel, Claude for the words. Each result is quality
checked and made again once if it isn't right. You approve before anything is posted."

### B2b. Caption for the detailed diagram

"The detailed view: the owner's input (left), the FIGGO server, the Pai orchestrator
(centre, Claude Opus 5.5 with its tools), and the AI models it calls (right). The bottom
row shows where prompts come from (Model Lab, then Prompt library) and where data is kept
(Supabase). Numbers show the order of the ten steps; dashed lines happen only when needed."

### B3. What happens, step by step

The ten steps below match the detailed diagram. The simple diagram groups them into five:
"You add a product" is step 1; "Pai decides" is steps 2–4; "The AI models make it" is
steps 5–7; "Quality check" is step 8; "You approve" is steps 9–10.

1. **The owner presses "Create my listing"** in the FIGGO app, after adding the product:
   name, kind, price (exactly as they type it), description, who it's for, details, one or
   two real photos, and answers to a few questions: what it's for (launch, sale,
   everyday), which pieces they want, any real offer, and a look they like.
2. **The FIGGO server starts a Pai run.** It records the request and runs Pai in the
   background. The owner sees progress live, piece by piece.
3. **Pai reads the context**: the product, photos, answers, and the business's name and
   kind. If something essential is missing (for example, no photo but a thumbnail is
   wanted), Pai asks the owner, and the run waits for the answer.
4. **Pai finds prompts** in the prompt library: the best tested templates for each piece.
   It picks one and fills in its gaps (the product, a surface, the light, the props, the
   mood). It cannot change the template's locked parts.
5. **Pai writes the listing words**: a tagline, a description and highlights. FIGGO's
   existing listing writer does this, and plain-code rules check every number and claim.
6. **Pai makes the pictures with GPT Image 2.6 Sunburst** (OpenAI's ChatGPT image model),
   one call per piece: website thumbnail (square, 1:1), Instagram poster (4:5), and sale
   poster (4:5, only with a real offer). Each call sends the filled-in prompt and the
   owner's product photo. These can run at the same time.
7. **Pai makes the intro reel with Seedance 2.5** (a video model), after the pictures. The
   product photo, or the kept thumbnail, becomes the reel's first frame, which keeps the
   product true to life. Video takes minutes, and Pai waits for it without blocking
   anything.
8. **Pai checks every result**: Claude looks at each picture and the reel. Is the product
   unchanged? Are the words spelt correctly? Were the rules kept? A failed check gets one
   redo, with the reason given. Prices and other exact words are drawn onto the image by
   FIGGO's code, never by the image model.
9. **Pai saves everything and finishes.** Every AI-made picture is labelled as AI-made.
   The listing profile (words, pictures, reel) appears on the owner's review screen, where
   they can keep, redo, ask for a change ("warmer light") or edit any word.
10. **Kept pieces become posts.** FIGGO's existing posts feature (draft, approve, publish)
    sends them through Zernio to Instagram and Facebook. Pai itself cannot publish
    anything.

### B4. The parts of the system

| Part | What it does | Status |
|---|---|---|
| FIGGO app (Products tab) | The owner adds products, answers questions, reviews results | Products: built. Questions and review screen: to build |
| FIGGO server | Starts Pai runs in the background and shows progress | To build |
| Pai orchestrator (Claude Opus 5.5, Anthropic) | Reads the context, plans, picks and fills prompts, checks results, decides redos | To build |
| GPT Image 2.6 Sunburst (OpenAI) | Makes every picture | Chosen by the team; to connect |
| Seedance 2.5 | Makes the intro reel | Chosen by the team; to connect |
| Prompt library | The team's tested prompt templates | To build |
| Model Lab | The team's tool for testing models side by side and voting | Built (by sudhin05) |
| Guardrails | Rules in code that every step must pass | Partly built; the rest to build |
| Supabase | The database and file storage | Built |
| Posts | Draft, approve and publish to Instagram and Facebook through Zernio | Built (by Kalam). Proven live: an image posts in about 15 seconds, a reel in about 50 seconds |

### B5. Which AI is called, and when

| AI model | When it is called | Calls in a typical run* |
|---|---|---|
| Claude Opus 5.5 (Anthropic) | Throughout: it is the orchestrator that plans and decides | Several short turns |
| Claude Opus 5.5 | Writing the listing words (step 5) | 1 (plus 1 if the rules catch a problem) |
| Claude Opus 5.5 | Checking each picture and the reel (step 8) | 4 |
| GPT Image 2.6 Sunburst (OpenAI) | Making each picture (step 6) | 3, plus at most 1 redo each |
| Seedance 2.5 | Making the intro reel (step 7), after the pictures | 1, plus at most 1 redo |

*A typical run: listing words, website thumbnail, Instagram poster, sale poster and intro
reel.

**Steps that use no AI:** finding prompts (a search of the library), drawing exact words
and prices (FIGGO's code), and reading or saving data.

**Cost:** every call's real cost is recorded, and each run stops at a spending cap. Prices
per call are to confirm.

### B6. How Pai uses the team's prompt sheet

1. The team writes prompts in a **prompt sheet** (an Excel file, one prompt per row:
   category, prompt, reference image, shape, what to check).
2. The **Model Lab** runs each prompt on several models side by side, and the team scores
   the results (text, realism, brand colour) and votes.
3. Prompts the team keeps are **imported** into the **prompt library**: one template file
   per prompt, stored with FIGGO's code and reviewed like code. Each template records the
   piece it makes, the products and businesses it suits, its style and shape, its text
   with gaps to fill, its locked parts, the best model, what to check, and the team's
   scores.
4. When Pai needs a picture, it **searches the library** for the best templates for that
   piece and product, picks one and fills in the gaps.
5. Before anything is sent to an image model, FIGGO **checks the locked parts are
   untouched**. These are the sentences that keep pictures honest, such as "Preserve its
   exact shape, colours, label and any text on it", "Do not add any words" and
   "No people".
6. To change a prompt, the team edits the sheet, tests it in the Model Lab and imports it
   again. Each template has a version, so every result records exactly which prompt made
   it.

### B7. Rules that keep it honest

| Rule | Why |
|---|---|
| Prices and offers appear only as the owner entered them. A "was" price appears only if the owner confirms the product really sold at that price | Australian Consumer Law: invented prices or discounts mislead buyers |
| The product must look like the real product (shape, colours, label) | A buyer must receive what they saw |
| No invented numbers or claims in the words ("best in Australia", "guaranteed", "cures") | Australian Consumer Law |
| No people in generated pictures | An invented person using a product reads like a real customer review; for clinics, AHPRA rules forbid testimonials |
| AI-made pictures are labelled | Honesty with buyers |
| Real estate businesses get no AI-generated scenes, only their own real photos | Real estate advertising rules |
| Each business sees only its own data | Privacy and security |
| Spending caps per run and per business each month | Cost control |
| Pai cannot publish; only the owner's approval does | The owner stays in control |

These rules are enforced by FIGGO's code, not left to the AI.

### B8. Where the data is kept

| What | Where |
|---|---|
| Each Pai run: what was asked for, its plan and its status | Database table `pai_runs` |
| Each result (picture, reel, words): the prompt, model, check result, cost, kept or not | Database table `pai_outputs` |
| Questions Pai asked the owner, and the answers | Database table `pai_questions` |
| The files (photos, pictures, reels) | Supabase Storage, in a private folder |
| Posts made from kept results | The existing posts table |

### B9. Build plan

| Step | What | Done when |
|---|---|---|
| P1 | Prompt library: file format, loader, importer for the prompt sheets, first 10 templates | Templates load and pass checks |
| P2 | Runs, outputs and the background worker, with the website thumbnail through GPT Image 2.6 Sunburst | A thumbnail is made end to end |
| P3 | Checking results, and drawing exact words by code | A changed product or misspelt word is caught |
| P4 | The orchestrator with its first tools | "Create my listing" makes the words and a thumbnail |
| P5 | Instagram poster and sale poster, with the offer rules | Both made; a "was" price only with the owner's confirmation |
| P6 | The intro reel with Seedance 2.5 | A reel made from the product photo |
| P7 | The review screen and "use in a post" | A kept result becomes a draft post |
| P8 | Questions to the owner, redo and "change it", spending caps, live progress | The full journey works |

### B10. Open questions

- The exact API access for GPT Image 2.6 Sunburst and Seedance 2.5, including which
  provider and account Seedance runs through (to confirm).
- The price of each call, and the spending caps (to confirm).
- Where the "price before" for a sale is stored, and how the owner confirms it.
- Whether a brand kit (logo, colours) is part of this work or comes later.
- Confirming the rules for clinics and real estate.

### B11. Glossary

| Term | Meaning |
|---|---|
| Pai | FIGGO's master AI agent, which makes the product listing |
| Orchestrator | The AI that plans the work and decides which tool to use next |
| Tool | A specific action the orchestrator can ask for, such as "make a picture" |
| Prompt | The written instruction given to an AI model |
| Prompt template | A tested prompt with gaps to fill in, such as the product's kind or the lighting |
| Locked parts | Sentences in a template the AI may not change, because they keep results honest |
| Model Lab | The team's tool for comparing AI models side by side and voting |
| Listing profile | Everything Pai makes for one product: words, pictures and reel |
| Zernio | The service FIGGO uses to publish to Instagram and Facebook |
| Supabase | FIGGO's database and file storage |
| Claude Opus 5.5 | Anthropic's AI model, used as Pai's orchestrator and checker |
| GPT Image 2.6 Sunburst | OpenAI's ChatGPT image model, used for pictures |
| Seedance 2.5 | The video model used for the intro reel |
