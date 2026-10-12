/* CareTide website widget: a chat bubble on a business's own site.
 *
 * Served by GET /widget/<slug>.js (routers/public.py), which fills in __CARETIDE_CONFIG__
 * with that business's settings. Plain JavaScript with no build step and nothing global
 * except one guard flag, so it can't collide with the site it runs on.
 *
 * Clicking the bubble opens the business's chat page (/c/<slug>?embed=1) in a frame. All
 * the chat and enquiry traffic happens inside that frame, against our own server, so the
 * host site needs no special permissions and never sees the conversation.
 *
 * It only appears on the sites the business listed. That check is a courtesy (it keeps the
 * bubble off a site it would not work on); the real control is the frame-ancestors header
 * the server sends with the chat page, which the browser enforces.
 */
(function () {
  "use strict";
  var CFG = __CARETIDE_CONFIG__;
  if (window.__caretideWidget) return;
  var host = String(location.hostname || "").toLowerCase();
  if (CFG.hosts.indexOf(host) === -1) {
    if (window.console) console.info("CareTide chat: not shown on " + host + ". Add it to the widget's websites in CareTide.");
    return;
  }
  window.__caretideWidget = true;

  var appOrigin = new URL(CFG.app).origin;
  var left = CFG.position === "left";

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

  var side = left ? "left" : "right";
  var css = [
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
  ].join("");

  var mount = document.createElement("div");
  mount.id = "caretide-widget";
  // Shadow DOM keeps the site's styles off the bubble and ours off the site. "open" so
  // accessibility tools and our own browser tests can see inside; it protects nothing secret.
  var root = mount.attachShadow ? mount.attachShadow({ mode: "open" }) : mount;
  var style = document.createElement("style");
  style.textContent = css;
  root.appendChild(style);

  var btn = document.createElement("button");
  btn.type = "button";
  btn.className = "btn";
  btn.setAttribute("aria-expanded", "false");
  btn.setAttribute("aria-label", CFG.label + " (" + CFG.business + ")");
  btn.innerHTML = CHAT_ICON + '<span class="label"></span>';
  btn.querySelector(".label").textContent = CFG.label;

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
    btn.innerHTML = CHAT_ICON + '<span class="label"></span>';
    btn.querySelector(".label").textContent = CFG.label;
    btn.setAttribute("aria-label", CFG.label + " (" + CFG.business + ")");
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
})();
