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

const post = (id, day, status, angle, isoDate) => ({
  id, campaign_id: "cmp_1", business_id: "demo", day,
  scheduled_at: isoDate, timezone: "Australia/Sydney", angle,
  platforms: ["instagram", "facebook"],
  instagram_caption: "Caption " + day, facebook_post: "FB " + day, google_business_post: "",
  hashtags: ["#A", "#B", "#C"], image_headline: "H", image_brief: "B",
  rationale: "Why " + day, media_path: "x.jpg", status, attempts: 0, results: {}, error: null,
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
  created_at: new Date().toISOString(),
  post_ids: ["p1", "p2", "p3"],
  posts: [
    post("p1", 1, "awaiting_approval", "Just listed", soon(1, 9)),
    post("p2", 2, "scheduled", "Renovated kitchen", soon(2, 18)),
    post("p3", 3, "published", "Neighbourhood", soon(-2, 9)),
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
  "/api/stats": {
    campaigns: 1, posts_total: 3, published: 1, published_30d: 1, scheduled: 1,
    awaiting: 1, failed: 0, next_7_days: 2, by_platform: {instagram: 1},
    engagement_available: false,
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
};

const calls = [];

function fakeFetch(url, opts = {}) {
  const path = String(url).split("?")[0];
  calls.push({path, method: opts.method || "GET"});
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

console.log("\nNavigation — the bug that shipped");
check("dashboard is the landing view", shown($("v-dash")));
for (const [view, needs] of [["calendar", null], ["chat", null], ["posts", null],
                             ["brand", "/api/brand/assets"], ["accounts", "/api/business"]]) {
  const btn = window.document.querySelector(`#apNav button[data-view="${view}"]`);
  check(`nav button for "${view}" exists`, !!btn);
  btn.click();
  await wait(120);
  check(`clicking "${view}" shows it`, shown($("v-" + view)));
  check(`…and hides the dashboard`, !shown($("v-dash")));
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
check("upcoming list is populated", $("dashUpcoming").querySelectorAll(".ap-item").length > 0);
check("recently published is populated", $("dashRecent").querySelectorAll(".ap-item").length > 0);
check("is honest that engagement numbers are not available",
  $("dashRecent").textContent.toLowerCase().includes("not reading them back"));

console.log("\nCalendar");
window.document.querySelector('#apNav button[data-view="calendar"]').click();
await wait(120);
check("month grid drew 7 headers + 42 cells", $("cal").children.length === 49);
check("posts appear as pills", $("cal").querySelectorAll(".ap-pill").length >= 3);
// Specifically the day holding the post that still needs approving: a published post
// correctly offers no Approve button, and picking the first pill found lands on it.
const withPost = [...$("cal").querySelectorAll(".ap-cell")]
  .find(c => c.querySelector(".ap-pill.awaiting_approval"));
check("a day with a post awaiting approval is on the grid", !!withPost);
withPost.click();
await wait(120);
check("clicking a day opens the drawer", !!$("drawerBody"));
check("the drawer shows the post", $("drawerBody").querySelectorAll(".ap-pv").length > 0);
check("the drawer offers Approve", !!$("drawerBody").querySelector("[data-approve]"));
$("drawerClose").click();
await wait(80);
check("closing the drawer empties it", !$("drawerBody"));

console.log("\nPosts");
window.document.querySelector('#apNav button[data-view="posts"]').click();
await wait(120);
check("all three posts listed", $("postList").querySelectorAll(".ap-item").length === 3);
window.document.querySelector('[data-filter="published"]').click();
await wait(120);
check("filtering to published leaves one", $("postList").querySelectorAll(".ap-item").length === 1);

console.log("\nBrand & accounts");
window.document.querySelector('#apNav button[data-view="brand"]').click();
await wait(150);
check("brand voice is shown", $("brandBody").textContent.includes("Warm and local"));
check("the style-reference dropzone exists", !!$("refDrop"));
window.document.querySelector('#apNav button[data-view="accounts"]').click();
await wait(150);
check("accounts says nothing is connected", $("accountsBody").textContent.includes("not connected"));
check("accounts explains publishing is simulated", $("accountsBody").textContent.includes("simulated"));

console.log("\nChat");
window.document.querySelector('#apNav button[data-view="chat"]').click();
await wait(100);
check("example chips rendered", $("chips").querySelectorAll(".chip").length === 3);
check("composer is present", !!$("input") && !!$("send"));

console.log(`\n${failures ? failures + " FAILED" : "all checks passed"}`);
process.exit(failures ? 1 : 0);
