/**
 * Runs web/index.html in a headless DOM and clicks through it.
 *
 * This exists because a class-name collision between the sign-in screen and the app shell
 * shipped a completely dead navigation bar, and nothing in the Python suite could have
 * caught it. Anything that only checks the HTML parses would have missed it too: the page
 * loaded fine, the buttons just did nothing.
 *
 *   npm install jsdom
 *   node tests/ui/test_ui.mjs
 */

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";

const HERE = dirname(fileURLToPath(import.meta.url));
const PAGE = resolve(HERE, "../../web/index.html");

let failures = 0;
const check = (name, ok, extra = "") => {
  console.log(`${ok ? "  ok  " : "  FAIL"} ${name}${ok || !extra ? "" : "  — " + extra}`);
  if (!ok) failures++;
};

// --- a server that answers the way the real one does ------------------------------------

const post = (id, day, status, angle, isoDate, source = "customer") => ({
  id, campaign_id: "cmp_1", business_id: "demo", day,
  scheduled_at: isoDate, timezone: "Australia/Sydney", angle,
  platforms: ["instagram", "facebook"],
  instagram_caption: "Caption " + day, facebook_post: "FB " + day, google_business_post: "",
  hashtags: ["#A", "#B", "#C"], image_headline: "H", image_brief: "B",
  rationale: "Why " + day, media_path: "x.jpg", status, attempts: 0, results: {}, error: null,
  approved_at: null, source,
});

const soon = (days, hour) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  d.setHours(hour, 0, 0, 0);
  return d.toISOString();
};

const CAMPAIGN = {
  id: "cmp_1", business_id: "demo", campaign_type: "new_listing", title: "14 Cameron St launch",
  goal: "Fill the open home", summary: "Seven days.", prompt: "…",
  created_at: new Date().toISOString(), source: "customer",
  post_ids: ["p1", "p2", "p3", "p4"],
  posts: [
    // p1: a property post with no listing photos yet, so it's a brand graphic that says
    // what to upload. p2: an illustrated post that passed its check.
    {...post("p1", 1, "awaiting_approval", "Just listed", soon(1, 9)),
     creative: {family: "offer", visual: "photo", micro_label: "Just listed", key_points: [],
                image_prompt: "", layout: "graphic_statement", source: "graphic", labels: [],
                why_no_picture: "Add photos of the property to this campaign and this post will use them.",
                photo_request: "A photo of the front of 14 Cameron Street.", if_no_photo: "keep",
                photo_request_status: "open", provenance: {source: "graphic"}}},
    {...post("p2", 2, "scheduled", "Renovated kitchen", soon(2, 18)),
     creative: {family: "advice", visual: "photo", micro_label: "Buyer advice", key_points: [],
                image_prompt: "A bright kitchen", layout: "photo_lower", source: "ai_generated",
                labels: ["AI-generated illustration"], why_no_picture: null,
                format: "carousel", slides: [{title: "A", body: "a", picture: "none"}, {title: "B", body: "b", picture: "none"}],
                slide_media: [{path: "x-s2.jpg", source: "graphic"}, {path: "x-s3.jpg", source: "graphic"}],
                provenance: {source: "ai_generated", qa: {passed: true, ran: true}}}},
    post("p3", 3, "published", "Neighbourhood", soon(-2, 9)),
    // The one auto-written-at-signup post in the fixture, so the badge and the source
    // filter both have something real to find.
    post("p4", 4, "expired", "Open home reminder", soon(-1, 9), "baseline"),
  ],
};

// A second, smaller campaign, as if it had just been written by a chat turn -- used to
// exercise the inline campaign card that appears in the conversation.
const CHAT_CAMPAIGN = {
  id: "cmp_chat", business_id: "demo", campaign_type: "new_listing", title: "Spring open homes",
  goal: "Fill two open homes this weekend", summary: "Two days.", prompt: "…",
  created_at: new Date().toISOString(), post_ids: ["q1", "q2"],
  posts: [
    post("q1", 1, "awaiting_approval", "Saturday open home", soon(1, 10)),
    post("q2", 2, "awaiting_approval", "Sunday open home", soon(2, 10)),
  ],
};

const ROUTES = {
  "/api/health": {
    model: "claude-opus-5", effort: "high", publisher: "dryrun", live: false,
    publisher_detail: "DRY RUN — nothing is actually posted",
    business: "Wren & Co Property", business_is_demo: true, industry: "real_estate",
    timezone: "Australia/Sydney", now_local: "Mon 28 Sep 2026, 09:00",
    signed_in: true, auth_required: false, needs_onboarding: false,
  },
  "/api/campaigns": [CAMPAIGN],
  "/api/campaigns/cmp_chat": CHAT_CAMPAIGN,
  "/api/stats": {
    campaigns: 1, posts_total: 4, published: 1, published_30d: 1, scheduled: 1,
    awaiting: 1, expired: 1, failed: 0, next_7_days: 2, by_platform: {instagram: 1},
    engagement_available: false,
    approval_rate: 0.667, median_approve_minutes: 42,
    approved_campaign_types: {open_home: 1, new_listing: 2},
    failure_reasons: {},
    campaigns_by_source: {customer: 1}, approval_rate_by_source: {customer: 0.667},
    published_by_week: Array.from({length: 12}, (_, i) => ({
      week_start: new Date(Date.UTC(2026, 6, 13 + i * 7)).toISOString().slice(0, 10),
      by_platform: i === 11 ? {instagram: 2, facebook: 1} : i === 9 ? {google_business: 1} : {},
    })),
    usage_today: {spend_usd: 0.45, cap_usd: 5, requests: 2},
  },
  "/api/starters": [
    {id: "introduce", title: "Introduce Wren & Co to Balmain", why: "Start here.", brief: "Create a 7-day campaign…"},
  ],
  "/api/business": {
    profile: {name: "Wren & Co Property", industry: "real_estate", suburb: "Balmain", state: "NSW",
              areas_served: ["Balmain"], team: [{name: "Sophie Wren", role: "Principal"}],
              phone: "(02) 9555 8100", website: "w.com.au", instagram_handle: "@caretide123",
              timezone: "Australia/Sydney", brand_voice: "Warm and local.", avoid: ["Hype"]},
    connected: {instagram: false, facebook: false, google_business: false},
    publisher_detail: "DRY RUN — nothing is actually posted", live: false,
  },
  "/api/brand/assets": [],
  "/api/brand/settings": {primary: null, accent: null, colours_set_by_owner: false,
                          effective: {primary: "#1C3D44", accent: "#E07A3F"},
                          rights_acknowledged_at: null, has_logo: false,
                          rights_text: "I confirm that I own or have permission to upload and use these images."},
};

const calls = [];

// A server-sent-events body shaped exactly like chat_stream()'s output, so send()'s real
// reader.getReader() / TextDecoder loop runs unmodified against it.
function sseBody(frames) {
  const enc = new TextEncoder();
  const chunks = frames.map(([event, data]) => enc.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
  let i = 0;
  return { getReader: () => ({ read: async () => i < chunks.length ? {value: chunks[i++], done: false} : {value: undefined, done: true} }) };
}

let nextStreamFrames = null;   // set by a test just before calling send()
let nextBaselineFrames = null;   // set by a test just before submitting onboarding

function fakeFetch(url, opts = {}) {
  const path = String(url).split("?")[0];
  const method = opts.method || "GET";
  calls.push({path, method});

  if (path === "/api/chat/stream") {
    return Promise.resolve({ok: true, status: 200, body: sseBody(nextStreamFrames || [])});
  }
  if (path === "/api/campaigns/first-two-weeks") {
    return Promise.resolve({ok: true, status: 200, body: sseBody(nextBaselineFrames || [])});
  }
  if (path === "/api/onboarding" && method === "POST") {
    const sent = JSON.parse(opts.body);
    return Promise.resolve({ok: true, status: 200, json: async () => ({
      business: sent.name, business_id: "test-biz", timezone: "Australia/Sydney",
      needs_onboarding: false, start_posting: sent.start_posting,
    })});
  }
  // A hand-edit, reschedule, discard or approve doesn't need its own fixture: these tests
  // check the request was made and the UI's own state (not a re-fetched server truth).
  if (path.endsWith("/photo-request/skip")) {
    return Promise.resolve({ok: true, status: 200, json: async () => ({reworking: false})});
  }
  if (method !== "GET" && (/^\/api\/posts\//.test(path) || /^\/api\/campaigns\/.+\/approve$/.test(path))) {
    return Promise.resolve({ok: true, status: 200, json: async () => ({})});
  }
  const body = ROUTES[path];
  if (body === undefined) {
    return Promise.resolve({ok: false, status: 404, json: async () => ({detail: "not found"})});
  }
  return Promise.resolve({ok: true, status: 200, json: async () => body});
}

// --- boot the page ------------------------------------------------------------------------

const dom = new JSDOM(readFileSync(PAGE, "utf8"), {
  runScripts: "dangerously",
  url: "http://localhost:8000/",
  pretendToBeVisual: true,
  beforeParse(win) {
    win.fetch = fakeFetch;
    win.confirm = () => true;
    win.alert = () => {};
    // jsdom doesn't implement these; send() needs them to read the streamed response.
    win.TextDecoder = TextDecoder;
    win.TextEncoder = TextEncoder;
  },
});

const { window } = dom;
const $ = (id) => window.document.getElementById(id);
const shown = (el) => !!el && !el.hidden && el.classList.contains("on");
const wait = (ms) => new Promise(r => setTimeout(r, ms));

await wait(600);   // boot() is async: health, campaigns, stats, starters

console.log("\nBoot");
check("errors on load", !window.__err, window.__err);
check("the app screen is showing", !$("app").hidden);
check("the sign-in gate is hidden", $("gate").hidden);
check("it called /api/health, /api/campaigns and /api/stats",
  ["/api/health", "/api/campaigns", "/api/stats"].every(p => calls.some(c => c.path === p)));
check("the toast is a live region, so a screen reader hears it fire, not just sighted users",
  $("toast").getAttribute("role") === "status" && $("toast").getAttribute("aria-live") === "polite");

console.log("\nNavigation — the bug that shipped");
check("dashboard is the landing view", shown($("v-dash")));
check("the dashboard nav item marks itself current for assistive tech",
  window.document.querySelector('#apNav button[data-view="dash"]').getAttribute("aria-current") === "page");
for (const [view, needs] of [["calendar", null], ["chat", null], ["posts", null], ["analytics", null],
                             ["brand", "/api/brand/assets"], ["accounts", "/api/business"]]) {
  const btn = window.document.querySelector(`#apNav button[data-view="${view}"]`);
  check(`nav button for "${view}" exists`, !!btn);
  btn.click();
  await wait(120);
  check(`clicking "${view}" shows it`, shown($("v-" + view)));
  check(`…and hides the dashboard`, !shown($("v-dash")));
  check(`…and moves aria-current to it, off "dash"`, btn.getAttribute("aria-current") === "page"
    && !window.document.querySelector('#apNav button[data-view="dash"]').hasAttribute("aria-current"));
  if (needs) check(`…and loaded ${needs}`, calls.some(c => c.path === needs));
}

// Clicking the icon inside a button must work too — that was half the original bug.
console.log("\nClicking the icon inside a nav button");
const svg = window.document.querySelector('#apNav button[data-view="dash"] svg');
svg.dispatchEvent(new window.MouseEvent("click", {bubbles: true}));
await wait(120);
check("clicking the svg still switches view", shown($("v-dash")));

console.log("\nDashboard content");
check("stat tiles rendered", $("dashTiles").children.length >= 4);
check("shows 2 posts in the next 7 days", $("dashTiles").textContent.includes("2"));
check("needs-you strip mentions the waiting post", $("dashNeeds").textContent.includes("1 post"));
check("needs-you strip mentions the expired post", $("dashNeeds").textContent.includes("1") && $("dashNeeds").textContent.toLowerCase().includes("expired"));
check("upcoming list is populated", $("dashUpcoming").querySelectorAll(".ap-item").length > 0);
check("recently published is populated", $("dashRecent").querySelectorAll(".ap-item").length > 0);
check("is honest that engagement numbers are not available",
  $("dashRecent").textContent.toLowerCase().includes("not reading them back"));
check("dashboard tiles surface the expired count", $("dashTiles").textContent.toLowerCase().includes("expired"));

// The expired-post bug: a post whose time passed unapproved must be recoverable, not stuck.
console.log("\nExpired posts (the bug real demo data exposed)");
$("reviewExpired").click();
await wait(120);
check("Review expired switches to the Posts view", shown($("v-posts")));
check("...with the Expired filter selected and the one expired post shown",
  $("postList").querySelectorAll(".ap-item").length === 1);

console.log("\nCalendar");
window.document.querySelector('#apNav button[data-view="calendar"]').click();
await wait(120);
check("month grid drew 7 headers + 42 cells", $("cal").children.length === 49);
check("posts appear as pills", $("cal").querySelectorAll(".ap-pill").length >= 4);
check("pills show a thumbnail image", !!$("cal").querySelector(".ap-pill.thumb img"));
check("a past day is visually distinguished from a future one",
  $("cal").querySelectorAll(".ap-cell.past").length > 0);
// Specifically the day holding the post that still needs approving: a published post
// correctly offers no Approve button, and picking the first pill found lands on it.
const withPost = [...$("cal").querySelectorAll(".ap-cell")]
  .find(c => c.querySelector(".ap-pill.awaiting_approval"));
check("a day with a post awaiting approval is on the grid", !!withPost);
check("its pill is draggable, so it can be reschedule by dragging to another day",
  !!withPost.querySelector(".ap-pill[draggable=\"true\"]"));
check("a calendar cell is a real keyboard target, not click-only",
  withPost.getAttribute("role") === "button" && withPost.getAttribute("tabindex") === "0");
check("...with a label a screen reader can announce (not just a bare day number)",
  (withPost.getAttribute("aria-label") || "").length > 5);
withPost.focus();
withPost.click();
await wait(120);
check("clicking a day opens the drawer", !!$("drawerBody"));
check("the drawer shows the post", $("drawerBody").querySelectorAll(".ap-pv").length > 0);
check("the drawer offers Approve", !!$("drawerBody").querySelector("[data-approve]"));
check("an editable post offers a new picture", !!$("drawerBody").querySelector("[data-regen]"));
const pic = $("drawerBody").querySelector(".ap-pic");
check("the post says where its picture came from", !!pic && pic.textContent.includes("Brand graphic"));
check("...and, for a property post with no photos, what to upload",
  pic.textContent.includes("Add photos of the property"));
check("...with the upload one click away", !!pic.querySelector('[data-addphotos="cmp_1"]'));
check("the owner sees the photo idea, not an image-model prompt",
  pic.textContent.includes("Photo idea") && !$("drawerBody").textContent.includes("for the image model"));
check("the AI's photo request is shown on the post, with add and skip",
  pic.textContent.includes("front of 14 Cameron Street")
  && !!pic.querySelector('[data-postphoto="p1"]') && !!pic.querySelector('[data-skipphoto="p1"]'));
check("the words on the image are editable in place",
  pic.querySelector('[data-words-head="p1"]').value === "H"
  && pic.querySelector('[data-words-micro="p1"]').value === "Just listed");

check("the drawer identifies itself as a dialog", $("drawerBody").getAttribute("role") === "dialog"
  && $("drawerBody").getAttribute("aria-modal") === "true");
check("opening it moves keyboard focus inside, not left on the calendar behind it",
  window.document.activeElement === $("drawerBody"));

console.log("\nDrawer: keyboard open/close returns focus, doesn't strand it on <body>");
window.document.dispatchEvent(new window.KeyboardEvent("keydown", {key: "Escape", bubbles: true}));
await wait(50);
check("Escape closes the drawer", !$("drawerBody"));
check("...and gives focus back to the calendar cell that opened it",
  window.document.activeElement === withPost);
withPost.dispatchEvent(new window.KeyboardEvent("keydown", {key: "Enter", bubbles: true, cancelable: true}));
await wait(120);
check("pressing Enter on a focused cell opens it too, not just a mouse click",
  !!$("drawerBody"));

console.log("\nDouble-submit protection (a fast double-click must not fire the request twice)");
const approveBtnInDrawer = $("drawerBody").querySelector("[data-approve]");
calls.length = 0;
approveBtnInDrawer.click();
check("the Approve button disables itself the instant it's clicked, before the request resolves",
  approveBtnInDrawer.disabled);
await wait(150);

console.log("\nPost preview: platform tabs and inline editing");
// p1 carries instagram + facebook, so it should offer tabs between them.
const tabs = $("drawerBody").querySelectorAll(".ap-ptab");
check("platform tabs are offered", tabs.length === 2);
check("instagram tab starts active", tabs[0].classList.contains("active"));
check("the instagram pane is visible, facebook's is not",
  !$("drawerBody").querySelector('[data-pane="instagram"]').hidden &&
  $("drawerBody").querySelector('[data-pane="facebook"]').hidden);
tabs[1].click();
check("clicking the Facebook tab swaps the visible pane",
  $("drawerBody").querySelector('[data-pane="facebook"]').hidden === false &&
  $("drawerBody").querySelector('[data-pane="instagram"]').hidden === true);
check("...and moves the active class to it", tabs[1].classList.contains("active") && !tabs[0].classList.contains("active"));

const fbPane = $("drawerBody").querySelector('[data-pane="facebook"]');
const editBtn = fbPane.querySelector('[data-editbtn="facebook_post"]');
check("an Edit button is offered on an editable post's copy", !!editBtn);
editBtn.click();
const area = fbPane.querySelector('textarea[data-edit="facebook_post"]');
check("editing reveals a textarea with the original text", !area.hidden && area.value === "FB 1");
check("...and hides the Edit button, showing Save and Cancel instead",
  editBtn.hidden && !fbPane.querySelector('[data-savebtn="facebook_post"]').hidden &&
  !fbPane.querySelector('[data-cancelbtn="facebook_post"]').hidden);

area.value = "A shorter, punchier version";
area.dispatchEvent(new window.Event("input", {bubbles: true}));
check("the character count updates live as the customer types",
  fbPane.querySelector('[data-count="facebook_post"]').textContent.includes("A shorter, punchier version".length));

fbPane.querySelector('[data-cancelbtn="facebook_post"]').click();
check("Cancel restores the original text", area.value === "FB 1");
check("...and shows Edit again", !fbPane.querySelector('[data-editbtn="facebook_post"]').hidden && area.hidden);

editBtn.click();
fbPane.querySelector('textarea[data-edit="facebook_post"]').value = "Saved version";
fbPane.querySelector('[data-savebtn="facebook_post"]').click();
await wait(80);
check("Save posts the edit to the real endpoint",
  calls.some(c => c.path === "/api/posts/p1/edit" && c.method === "POST"));

check("Discard is offered on an unapproved post", !!$("drawerBody").querySelector('[data-discard="p1"]'));

$("drawerClose").click();
await wait(80);
check("closing the drawer empties it", !$("drawerBody"));

// p4 is the expired post: its time passed before anyone approved it.
const expiredCell = [...$("cal").querySelectorAll(".ap-cell")].find(c => c.querySelector(".ap-pill.expired"));
check("the expired post is on the grid, styled distinctly", !!expiredCell);
expiredCell.click();
await wait(120);
check("the drawer explains what happened to an expired post",
  $("drawerBody").textContent.includes("never published"));
check("...and offers Reschedule instead of Save time",
  $("drawerBody").querySelector('[data-save="p4"]').textContent.trim() === "Reschedule");
check("...and Discard", !!$("drawerBody").querySelector('[data-discard="p4"]'));
check("...but not Approve -- its time has already passed", !$("drawerBody").querySelector('[data-approve="p4"]'));
$("drawerClose").click();
await wait(80);

console.log("\nCalendar: drag a pill to another day to reschedule it");
window.document.querySelector('#apNav button[data-view="calendar"]').click();
await wait(120);
const dragPill = $("cal").querySelector('.ap-pill[draggable="true"]');
const fromDay = dragPill.closest("[data-day]").dataset.day;
const targetCell = [...$("cal").querySelectorAll("[data-day]")]
  .find(c => c.dataset.day > fromDay && !c.classList.contains("past"));
dragPill.dispatchEvent(new window.Event("dragstart", {bubbles: true}));
targetCell.dispatchEvent(new window.Event("dragover", {bubbles: true, cancelable: true}));
targetCell.dispatchEvent(new window.Event("drop", {bubbles: true, cancelable: true}));
await wait(80);
check("dropping a pill on another day PATCHes that post's schedule",
  calls.some(c => c.method === "PATCH" && /^\/api\/posts\//.test(c.path)));

console.log("\nPosts");
window.document.querySelector('#apNav button[data-view="posts"]').click();
await wait(120);
window.document.querySelector('[data-filter="all"]').click();
await wait(120);
check("all four posts listed", $("postList").querySelectorAll(".ap-item").length === 4);
check("the active filter chip says so for a screen reader, not just by its colour",
  window.document.querySelector('[data-filter="all"]').getAttribute("aria-pressed") === "true");
window.document.querySelector('[data-filter="published"]').click();
await wait(120);
check("filtering to published leaves one", $("postList").querySelectorAll(".ap-item").length === 1);
check("switching filters flips aria-pressed on both chips, not just the visual style",
  window.document.querySelector('[data-filter="published"]').getAttribute("aria-pressed") === "true"
  && window.document.querySelector('[data-filter="all"]').getAttribute("aria-pressed") === "false");
window.document.querySelector('[data-filter="all"]').click();
await wait(120);

console.log("\nPosts: source badge and filter (K7)");
check("the auto-written post carries a source badge", [...$("postList").querySelectorAll(".ap-item")]
  .some(el => el.textContent.includes("written for you")));
check("a customer-written post carries no source badge",
  $("postList").querySelectorAll(".ap-pill.source-baseline").length === 1);   // exactly the one
check("the source filter row is offered",
  !!window.document.querySelector('[data-source-filter="baseline"]'));
window.document.querySelector('[data-source-filter="baseline"]').click();
await wait(120);
check("filtering to auto-written leaves one", $("postList").querySelectorAll(".ap-item").length === 1);
window.document.querySelector('[data-source-filter="all"]').click();
await wait(120);
check("clearing the source filter restores all four", $("postList").querySelectorAll(".ap-item").length === 4);

console.log("\nBrand & accounts");
window.document.querySelector('#apNav button[data-view="brand"]').click();
await wait(150);
check("brand voice is shown", $("brandBody").textContent.includes("Warm and local"));
check("the style-reference dropzone exists", !!$("refDrop"));
check("the brand kit offers a logo upload", !!$("brandBody").querySelector('[data-kitupload="logo"]'));
check("...brand colours", !!$("kitPrimary") && !!$("kitAccent"));
check("...the agency's own photos", !!$("brandBody").querySelector('[data-kitupload="team"]')
  && $("brandBody").textContent.includes("Your agency"));
check("...local photos with a suburb tag", !!$("kitSuburb") && !!$("brandBody").querySelector('[data-kitupload="locality"]'));
check("the rights acknowledgement is asked before anything is published", !!$("rightsAck"));
window.document.querySelector('#apNav button[data-view="accounts"]').click();
await wait(150);
check("accounts says nothing is connected", $("accountsBody").textContent.includes("not connected"));
check("accounts explains publishing is simulated", $("accountsBody").textContent.includes("simulated"));

console.log("\nChat");
window.document.querySelector('#apNav button[data-view="chat"]').click();
await wait(100);
check("example chips rendered", $("chips").querySelectorAll(".chip").length === 3);
check("composer is present", !!$("input") && !!$("send"));

console.log("\nChat: a saved campaign renders in the panel beside the chat, not stacked into the log");
check("the panel starts empty", $("campPanel").querySelector(".ap-camp-empty") !== null);

nextStreamFrames = [
  ["status", {label: "Reading your business profile…", done: false}],
  ["delta", {text: "Here is your two-day plan for the weekend."}],
  ["status", {label: "Done", done: true}],
  ["result", {
    session_id: "s1", reply: "Here is your two-day plan for the weekend.",
    campaign: CHAT_CAMPAIGN, campaign_id: CHAT_CAMPAIGN.id,
    usage: {requests: 3, input_tokens: 1000, output_tokens: 500, cost_usd: 0.24}, seconds: 91.4,
  }],
];
$("input").value = "Plan this weekend's two open homes";
$("send").click();
await wait(200);

check("the reply appears as a short chat bubble", $("log").textContent.includes("two-day plan for the weekend"));
check("...and the log does NOT also get a giant card", !$("log").querySelector(".ap-campcard"));
const card = $("campPanel").querySelector(".ap-campcard");
check("the campaign appears as a card in the panel instead", !!card);
check("it names the campaign", card.textContent.includes("Spring open homes"));
check("it lists one row per post", card.querySelectorAll(".ap-camprowhead").length === 2);
check("each row carries a thumbnail", card.querySelectorAll(".ap-camprowhead .thumb").length === 2);
check("each row's status pill is its own flex item, not sharing a line with the platforms text",
  [...card.querySelectorAll(".ap-camprowhead")].every(r => r.querySelector(".status") && r.querySelector(".line2")));
check("it offers to approve everything at once",
  !!card.querySelector('[data-approvecamp="cmp_chat"]') &&
  card.querySelector('[data-approvecamp="cmp_chat"]').textContent.includes("2"));
check("the toast announces a new campaign", $("toast").textContent.includes("2-day campaign"));

const row1 = card.querySelector('[data-togglepost="q1"]');
const body1 = card.querySelector('[data-postbody="q1"]');
check("a row's post is collapsed until clicked", body1.hidden);
row1.click();
check("clicking a row expands it into the full post preview",
  !body1.hidden && body1.querySelectorAll(".ap-pv").length === 1);

console.log("\nChat: editing one day updates the panel in place, not a second card");
nextStreamFrames = [
  ["result", {
    session_id: "s1", reply: "Done — only Saturday changed.",
    campaign: {...CHAT_CAMPAIGN, posts: [
      {...CHAT_CAMPAIGN.posts[0], instagram_caption: "A punchier Saturday caption"},
      CHAT_CAMPAIGN.posts[1],
    ]},
    campaign_id: CHAT_CAMPAIGN.id,
    usage: {requests: 1, input_tokens: 400, output_tokens: 120, cost_usd: 0.04}, seconds: 8.1,
  }],
];
$("input").value = "I don't like the Saturday post, punch it up";
$("send").click();
await wait(200);
check("only one campaign card exists -- the edit updated it, it didn't add another",
  $("campPanel").querySelectorAll(".ap-campcard").length === 1);
check("the updated copy is what's shown", $("campPanel").textContent.includes("A punchier Saturday caption"));
check("the toast says the campaign was updated, not that a new one was made",
  $("toast").textContent === "Campaign updated");

const approveBtn = $("campPanel").querySelector('[data-approvecamp="cmp_chat"]');
approveBtn.click();
await wait(150);
check("Approve all calls the campaign's real approve endpoint",
  calls.some(c => c.path === "/api/campaigns/cmp_chat/approve" && c.method === "POST"));

$("reset").click();
check("starting a new conversation clears the panel back to empty",
  $("campPanel").querySelector(".ap-camp-empty") !== null);

// The app refreshes every 10 seconds. That refresh used to rebuild the drawer from the
// server, which threw away a caption someone was halfway through typing and snapped the
// platform tab back to Instagram -- exactly the kind of thing that happens mid-demo.
console.log("\nThe 10-second refresh never clobbers someone mid-edit");
window.document.querySelector('#apNav button[data-view="calendar"]').click();
await wait(120);
[...$("cal").querySelectorAll(".ap-cell")].find(c => c.querySelector(".ap-pill.awaiting_approval")).click();
await wait(120);
const pv = $("drawerBody").querySelector('[data-post="p1"]');
pv.querySelector('[data-editbtn="instagram_caption"]').click();
pv.querySelector('textarea[data-edit="instagram_caption"]').value = "Half-typed new caption";
await window.loadAll({poll: true});
await wait(50);
const areaAfter = $("drawerBody").querySelector('[data-post="p1"] textarea[data-edit="instagram_caption"]');
check("a background refresh leaves an in-progress edit alone",
  !!areaAfter && !areaAfter.hidden && areaAfter.value === "Half-typed new caption");

$("drawerBody").querySelector('[data-post="p1"] [data-cancelbtn="instagram_caption"]').click();
$("drawerBody").querySelector('[data-post="p1"] .ap-ptab[data-tab="facebook"]').click();
await window.loadAll({poll: true});
await wait(50);
check("a refresh that does redraw the drawer keeps the tab the customer was reading",
  $("drawerBody").querySelector('[data-post="p1"] .ap-ptab.active').dataset.tab === "facebook" &&
  !$("drawerBody").querySelector('[data-post="p1"] [data-pane="facebook"]').hidden);
$("drawerClose").click();
await wait(50);

console.log("\nOnboarding: start posting today (K6)");
check("\"today\" is preselected", $("obForm").querySelector('input[name="obStartPosting"][value="today"]').checked);
check("\"I'll start it myself\" is offered",
  !!$("obForm").querySelector('input[name="obStartPosting"][value="manual"]'));

console.log("\nOnboarding: one-click demo fill");
check("the demo-fill button exists", !!$("obDemoFill"));
$("obDemoFill").click();
check("it fills every required field", $("obName").value && $("obIndustry").value &&
  $("obSuburb").value && $("obState").value);
check("...and the optional ones too", $("obAreas").value && $("obVoice").value && $("obAvoid").value);
check("picking a state reveals the derived timezone line", !$("obTz").hidden);
// Reset so the tests below aren't quietly relying on the demo data instead of their own.
$("obForm").reset();
$("obTz").hidden = true;

function fillRequiredOnboardingFields() {
  $("obName").value = "Bella Cafe";
  $("obIndustry").value = "cafe";
  $("obSuburb").value = "Fremantle";
  $("obState").value = "WA";
}

fillRequiredOnboardingFields();
nextBaselineFrames = [
  ["status", {label: "Reading your business profile"}],
  ["status", {label: "Writing the campaign", done: true}],
  ["result", {campaign: {id: "cmp_baseline", posts: new Array(14).fill({})}}],
];
calls.length = 0;
$("obForm").dispatchEvent(new window.Event("submit", {bubbles: true, cancelable: true}));
await wait(150);
check("submitting with \"today\" selected calls /api/onboarding",
  calls.some(c => c.path === "/api/onboarding" && c.method === "POST"));
check("...then offers the optional logo-and-photos step", !$("obPhotos").hidden && $("app").hidden);
check("...which nothing has been written behind yet",
  !calls.some(c => c.path === "/api/campaigns/first-two-weeks"));
check("...and which can be skipped", !!$("obPhotosSkip"));
$("obPhotosSkip").click();
await wait(250);
check("...and then starts writing the first two weeks",
  calls.some(c => c.path === "/api/campaigns/first-two-weeks" && c.method === "POST"));
check("the dashboard banner ends up hidden again once the campaign is ready", $("dashBaseline").hidden);
check("the toast announces the finished campaign", $("toast").textContent.includes("first two weeks"));

fillRequiredOnboardingFields();
calls.length = 0;
window.document.querySelector('input[name="obStartPosting"][value="manual"]').checked = true;
$("obForm").dispatchEvent(new window.Event("submit", {bubbles: true, cancelable: true}));
await wait(150);
$("obPhotosDone").click();
await wait(150);
check("submitting with \"manual\" selected still calls /api/onboarding",
  calls.some(c => c.path === "/api/onboarding" && c.method === "POST"));
check("...but never calls the first-two-weeks endpoint",
  !calls.some(c => c.path === "/api/campaigns/first-two-weeks"));

console.log("\nDashboard: nothing written yet (K12 item 2 -- an abandoned or never-started run)");
ROUTES["/api/campaigns"] = [];   // no posts, and the fixture never sets baseline_generated_at
await window.loadAll();
check("the empty-state card is shown", !$("dashEmpty").hidden);

calls.length = 0;
nextBaselineFrames = [["result", {campaign: null}]];   // a refusal: the model asked a question instead
$("writeFirstTwoWeeks").click();
check("the button disables itself immediately", $("writeFirstTwoWeeks").disabled);
await wait(150);
check("clicking it calls the first-two-weeks endpoint",
  calls.some(c => c.path === "/api/campaigns/first-two-weeks" && c.method === "POST"));
check("a run that saves nothing leaves the button usable again", !$("writeFirstTwoWeeks").disabled);
check("...and the empty-state card is still shown, since nothing was written", !$("dashEmpty").hidden);

ROUTES["/api/campaigns"] = [CAMPAIGN];   // restore, so a saved run hides the card again
nextBaselineFrames = [["result", {campaign: {id: "cmp_baseline2", posts: new Array(14).fill({})}}]];
$("writeFirstTwoWeeks").click();
await wait(150);
check("a run that actually saves a campaign hides the empty-state card", $("dashEmpty").hidden);

console.log("\nAnalytics (K9)");
window.document.querySelector('#apNav button[data-view="analytics"]').click();
await wait(120);
const an = $("analyticsBody");
check("the headline tiles show the real approval rate and median time",
  an.textContent.includes("67%") && an.textContent.includes("42 min"));
check("campaigns tile splits yours from written-for-you", an.textContent.includes("1 yours · 0 written for you"));
const cols = an.querySelectorAll("#vizWeekly .viz-col");
check("the weekly chart draws one column per week, all 12", cols.length === 12);
check("a legend names all three platforms with their 12-week totals",
  an.querySelector(".viz-legend").textContent.includes("Instagram · 2")
  && an.querySelector(".viz-legend").textContent.includes("Google Business · 1"));
check("a quiet week draws no bar at all, not a fake sliver",
  cols[0].querySelectorAll("rect.viz-s1, rect.viz-s2, rect.viz-s3, path").length === 0);
check("the latest week stacks two platforms, the top one rounded at its end",
  cols[11].querySelectorAll("rect.viz-s1").length === 1 && cols[11].querySelectorAll("path.viz-s2").length === 1);
check("every column is keyboard-reachable with a spoken summary",
  cols[11].getAttribute("tabindex") === "0" && cols[11].getAttribute("aria-label").includes("2 Instagram"));
cols[11].dispatchEvent(new window.FocusEvent("focus"));
check("focusing a column shows the same tooltip hover does", !$("vizTip").hidden
  && $("vizTip").textContent.includes("Total") && $("vizTip").textContent.includes("3"));
cols[11].dispatchEvent(new window.FocusEvent("blur"));
check("...and blurring hides it", $("vizTip").hidden);

$("vizWeeklyTable").click();
await wait(50);
check("Show as table swaps the chart for a real table, every week a row",
  !$("vizWeeklyTableBody").hidden && $("vizWeekly").hidden
  && $("vizWeeklyTableBody").querySelectorAll("tbody tr").length === 12);
check("...and the button says what it does now, with aria-expanded to match",
  $("vizWeeklyTable").textContent.includes("chart") && $("vizWeeklyTable").getAttribute("aria-expanded") === "true");
check("...and keyboard focus stays on the button through the re-render",
  window.document.activeElement === $("vizWeeklyTable"));
$("vizWeeklyTable").click();
await wait(50);

const bars = an.querySelectorAll(".viz-hbar");
check("campaign types are sorted most-approved first, labels made readable",
  bars.length === 2 && bars[0].textContent.includes("New listing") && bars[0].textContent.includes("2"));
// Found by screenshot, not by any DOM check: an inline <span> ignores width/height, so every
// bar rendered at zero size while its label and number looked fine.
check("each bar is a block box, so its width actually draws",
  window.getComputedStyle(bars[0].querySelector(".bar")).display === "block");
check("no failures says so plainly instead of drawing an empty table",
  an.textContent.includes("Nothing has failed to publish"));
check("today's budget is a real meter with its value exposed",
  an.querySelector('[role="meter"]').getAttribute("aria-valuenow") === "0.45");

const statsBefore = ROUTES["/api/stats"];
ROUTES["/api/stats"] = {...statsBefore, published_by_week: statsBefore.published_by_week.map(w => ({...w, by_platform: {}})),
                        approval_rate: null, median_approve_minutes: null};
await window.loadAll();
check("with nothing published, the chart is an honest empty state, not a flat axis of zeros",
  !$("vizWeekly") && $("analyticsBody").textContent.includes("Nothing has published in the last 12 weeks"));
check("a rate with nothing to compute from shows a dash, never 0%",
  $("analyticsBody").textContent.includes("nothing decided yet") && !$("analyticsBody").textContent.includes("0%"));
ROUTES["/api/stats"] = statsBefore;
await window.loadAll();

console.log("\nDark mode (K10)");
const html = window.document.documentElement;
check("the theme toggle is offered, off to begin with", $("themeToggle").getAttribute("aria-pressed") === "false");
$("themeToggle").click();
check("clicking it switches the page to dark", html.dataset.theme === "dark"
  && $("themeToggle").getAttribute("aria-pressed") === "true");
check("...and remembers the choice for next visit", window.localStorage.getItem("ct-theme") === "dark");
$("themeToggle").click();
check("clicking again switches back to light", html.dataset.theme === "light"
  && window.localStorage.getItem("ct-theme") === "light");
window.document.querySelector('#apNav button[data-view="posts"]').click();
await wait(80);
check("the active filter chip carries no inline colour, so it can follow the theme",
  !window.document.querySelector('[data-filter="all"]').hasAttribute("style"));
const pageCss = window.document.querySelector("style").textContent;
const afterTokens = pageCss.slice(pageCss.indexOf(':root[data-theme="dark"]'));
const strayHex = afterTokens.slice(afterTokens.indexOf("}") + 1).match(/#[0-9a-f]{3,8}\b/gi);
check("no hardcoded colour anywhere below the token block", !strayHex, strayHex && strayHex.join(" "));

console.log("\nPhoto requests and carousels");
window.document.querySelector('#apNav button[data-view="dash"]').click();
await wait(120);
check("the dashboard lists the photos the AI asked for", !$("dashPhotos").hidden
  && $("dashPhotos").textContent.includes("front of 14 Cameron Street"));
calls.length = 0;
$("dashPhotos").querySelector('[data-skipphoto="p1"]').click();
await wait(150);
check("skipping one calls the skip endpoint",
  calls.some(c => c.path === "/api/posts/p1/photo-request/skip" && c.method === "POST"));
window.document.querySelector('#apNav button[data-view="calendar"]').click();
await wait(120);
const carouselCell = [...$("cal").querySelectorAll(".ap-cell")].find(c => c.querySelector(".ap-pill.scheduled"));
carouselCell.click();
await wait(120);
const strip = $("drawerBody").querySelector(".ap-slides");
check("a carousel shows its slides under the cover", !!strip && strip.querySelectorAll("img").length === 2
  && strip.textContent.includes("3 images"));
check("...served from the slide endpoint", strip.querySelector("img").getAttribute("src").startsWith("/media/p2/slides/1.jpg"));
$("drawerClose").click();
await wait(50);

console.log("\nWords on the image");
window.document.querySelector('#apNav button[data-view="calendar"]').click();
await wait(120);
const editableCell = [...$("cal").querySelectorAll(".ap-cell")]
  .find(c => c.querySelector(".ap-pill.awaiting_approval"));
editableCell.click();
await wait(120);
$("drawerBody").querySelector('[data-words-head="p1"]').value = "Open this Saturday";
$("drawerBody").querySelector('[data-words="p1"]').click();
await wait(150);
check("updating the headline posts to the edit endpoint",
  calls.some(c => c.path === "/api/posts/p1/edit" && c.method === "POST"));

console.log(`\n${failures ? failures + " FAILED" : "all checks passed"}`);
process.exit(failures ? 1 : 0);
