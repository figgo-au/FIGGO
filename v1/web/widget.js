/* CareTide website widget: what a business adds to its own site with one script tag.
 *
 * Served by GET /widget/<slug>.js (routers/public.py), which fills in __CARETIDE_CONFIG__
 * with that business's settings. Plain JavaScript with no build step and nothing global
 * except one guard flag, so it can't collide with the site it runs on. Two parts, each
 * switched on separately in Settings:
 *
 * - The chat bubble. Clicking it opens the business's chat page (/c/<slug>?embed=1) in a
 *   frame. All the chat and enquiry traffic happens inside that frame, against our own
 *   server, so the host site needs no special permissions and never sees the conversation.
 * - The latest posts. Wherever the site places <div data-caretide-posts></div>, the
 *   business's recently published posts appear, fetched fresh on each page view.
 *
 * Both only appear on the sites the business listed. For the bubble that check is a
 * courtesy; the real control is the frame-ancestors header the server sends with the chat
 * page, which the browser enforces. For the posts, the server only lets listed sites read
 * the list.
 */
(function () {
  "use strict";
  var CFG = __CARETIDE_CONFIG__;
  if (window.__caretideWidget) return;
  var host = String(location.hostname || "").toLowerCase();
  if (CFG.hosts.indexOf(host) === -1) {
    if (window.console) console.info("CareTide: not shown on " + host + ". Add it to the widget's websites in CareTide.");
    return;
  }
  window.__caretideWidget = true;

  var appOrigin = new URL(CFG.app).origin;

  function shadow(el) {
    // Shadow DOM keeps the site's styles off our parts and ours off the site. "open" so
    // accessibility tools and our own browser tests can see inside; it protects nothing secret.
    return el.attachShadow ? el.attachShadow({ mode: "open" }) : el;
  }

  function addStyle(root, css) {
    var style = document.createElement("style");
    style.textContent = css;
    root.appendChild(style);
  }

  function whenReady(fn) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", fn);
    else fn();
  }

  // --- the chat bubble -----------------------------------------------------------------------

  function mountBubble() {
    var left = CFG.position === "left";
    var side = left ? "left" : "right";

    function chatUrl() {
      var params = new URLSearchParams();
      params.set("embed", "1");
      params.set("w", CFG.page);
      params.set("ref", (location.origin + location.pathname).slice(0, 200));
      new URLSearchParams(location.search).forEach(function (v, k) {
        if (k.indexOf("utm_") === 0 || k === "gclid" || k === "fbclid") params.set(k, v.slice(0, 200));
      });
      return CFG.app + "/c/" + encodeURIComponent(CFG.chat) + "?" + params.toString();
    }

    var CHAT_ICON = '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
    var CLOSE_ICON = '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>';

    var mount = document.createElement("div");
    mount.id = "caretide-widget";
    var root = shadow(mount);
    addStyle(root, [
      ":host{all:initial}",
      "*{box-sizing:border-box;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}",
      ".btn{position:fixed;bottom:20px;" + side + ":20px;z-index:2147483000;display:flex;align-items:center;gap:8px;",
      "height:52px;padding:0 18px 0 16px;border:0;border-radius:26px;cursor:pointer;color:#fff;font-size:15px;font-weight:600;",
      "background:#2b55df;background:oklch(0.52 0.21 264);box-shadow:0 6px 20px rgba(15,23,42,.25);transition:transform .15s ease}",
      ".btn:hover{transform:translateY(-1px)}",
      ".btn:focus-visible{outline:3px solid #f5b400;outline-offset:3px}",
      ".btn.open{width:52px;padding:0;justify-content:center}",
      ".btn.open .label{display:none}",
      ".panel{position:fixed;bottom:84px;" + side + ":20px;z-index:2147483000;width:380px;height:600px;",
      "max-height:calc(100vh - 104px);border-radius:16px;overflow:hidden;background:#fff;",
      "box-shadow:0 12px 40px rgba(15,23,42,.3);display:none}",
      ".panel.open{display:block;animation:in .18s ease-out}",
      "iframe{width:100%;height:100%;border:0;display:block}",
      "@keyframes in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}",
      "@media (max-width:480px){.panel{inset:0;width:auto;height:auto;max-height:none;border-radius:0}.btn.open{display:none}}",
      "@media (prefers-reduced-motion:reduce){.panel.open{animation:none}.btn{transition:none}}"
    ].join(""));

    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn";
    btn.setAttribute("aria-expanded", "false");

    function showClosedButton() {
      btn.innerHTML = CHAT_ICON + '<span class="label"></span>';
      btn.querySelector(".label").textContent = CFG.label;
      btn.setAttribute("aria-label", CFG.label + " (" + CFG.business + ")");
    }
    showClosedButton();

    var panel = document.createElement("div");
    panel.className = "panel";
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", "Chat with " + CFG.business);
    var frame = null;

    function open() {
      if (!frame) {
        frame = document.createElement("iframe");
        frame.title = "Chat with " + CFG.business;
        frame.src = chatUrl();
        frame.setAttribute("allow", "clipboard-write");
        panel.appendChild(frame);
      }
      panel.classList.add("open");
      btn.classList.add("open");
      btn.setAttribute("aria-expanded", "true");
      btn.innerHTML = CLOSE_ICON + '<span class="label"></span>';
      btn.setAttribute("aria-label", "Close chat");
      setTimeout(function () { try { frame.focus(); } catch (e) { /* not ready yet */ } }, 50);
    }

    function close() {
      panel.classList.remove("open");
      btn.classList.remove("open");
      btn.setAttribute("aria-expanded", "false");
      showClosedButton();
      btn.focus();
    }

    btn.addEventListener("click", function () { panel.classList.contains("open") ? close() : open(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && panel.classList.contains("open")) close(); });
    // The chat page's own close button (in the frame) asks us to close. Only that frame, from
    // our own server, can: a message from anywhere else is ignored.
    window.addEventListener("message", function (e) {
      if (e.origin !== appOrigin || !frame || e.source !== frame.contentWindow) return;
      if (e.data && e.data.type === "caretide:close") close();
    });

    root.appendChild(panel);
    root.appendChild(btn);
    (document.body || document.documentElement).appendChild(mount);
  }

  // --- the latest posts ----------------------------------------------------------------------

  var FEED_CSS = [
    // Inherit the site's own font and colours, so the posts look like part of the page.
    ":host{display:block;font:inherit;color:inherit}",
    "*{box-sizing:border-box}",
    "h2{font:inherit;font-size:1.4em;font-weight:600;margin:0 0 .8em}",
    "ul{list-style:none;margin:0;padding:0;display:grid;gap:20px;grid-template-columns:repeat(auto-fill,minmax(220px,1fr))}",
    "li{display:flex;flex-direction:column;border:1px solid rgba(127,127,127,.25);border-radius:12px;overflow:hidden;background:rgba(127,127,127,.04)}",
    ".pic{position:relative;aspect-ratio:4/5;background:rgba(127,127,127,.12)}",
    ".pic img{width:100%;height:100%;object-fit:cover;display:block}",
    ".tag{position:absolute;top:8px;left:8px;background:rgba(0,0,0,.6);color:#fff;font-size:12px;padding:2px 8px;border-radius:999px}",
    ".body{padding:12px 14px 14px;display:flex;flex-direction:column;gap:8px;flex:1}",
    ".date{font-size:.8em;opacity:.7}",
    ".text{margin:0;font-size:.95em;line-height:1.45;white-space:pre-line;overflow:hidden;display:-webkit-box;-webkit-line-clamp:5;-webkit-box-orient:vertical}",
    "a{color:inherit;font-size:.9em;font-weight:600;margin-top:auto}",
    "a:focus-visible{outline:2px solid currentColor;outline-offset:2px}"
  ].join("");

  function dateText(iso) {
    try { return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }); }
    catch (e) { return ""; }
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;    // textContent only: nothing from the server becomes markup
    return e;
  }

  function renderFeed(slot, data) {
    var posts = (data && data.posts) || [];
    if (!posts.length) return;          // nothing published yet: leave the space empty
    var root = shadow(slot);
    addStyle(root, FEED_CSS);
    var section = el("section");
    section.setAttribute("aria-label", data.title || ("Latest posts from " + data.business));
    if (data.title) section.appendChild(el("h2", null, data.title));
    var list = el("ul");
    posts.forEach(function (p) {
      var li = el("li");
      if (p.image) {
        var pic = el("div", "pic");
        var img = el("img");
        img.src = p.image;
        img.alt = p.alt || "";
        img.loading = "lazy";
        img.decoding = "async";
        pic.appendChild(img);
        if (p.is_reel) pic.appendChild(el("span", "tag", "Reel"));
        li.appendChild(pic);
      }
      var body = el("div", "body");
      if (p.date) body.appendChild(el("span", "date", dateText(p.date)));
      if (p.text) body.appendChild(el("p", "text", p.text));
      if (p.link) {
        var a = el("a", null, p.platform === "facebook" ? "View on Facebook" : "View on Instagram");
        a.href = p.link;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        body.appendChild(a);
      }
      li.appendChild(body);
      list.appendChild(li);
    });
    section.appendChild(list);
    root.appendChild(section);
  }

  function mountFeed() {
    var slots = document.querySelectorAll("[data-caretide-posts]");
    if (!slots.length) return;
    fetch(CFG.feed.url, { credentials: "omit" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        for (var i = 0; i < slots.length; i++) if (!slots[i].shadowRoot) renderFeed(slots[i], data);
      })
      .catch(function () { /* the posts are extra: if they can't load, the page is unaffected */ });
  }

  if (CFG.bubble) whenReady(mountBubble);
  if (CFG.feed) whenReady(mountFeed);
})();
