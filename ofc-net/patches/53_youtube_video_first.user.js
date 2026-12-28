// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.
// ==UserScript==
// @name         OFC-Net YouTube Video-First Mode (Wave 16)
// @namespace    internal-userscripts
// @description  Halts YouTube below-the-fold image/DOM/API/ad/telemetry storms and adds a 1-click External Player launcher (ofc-vidplay via 127.0.0.1:4255) to isolate video decoding completely outside OFC-Net.
// @match        *://*.youtube.com/watch*
// @match        *://youtube.com/watch*
// @grant        none
// @run-at       document-start
// ==/UserScript==
(function () {
  "use strict";

  if (window.__ofcYtVideoFirstLoaded) return;
  window.__ofcYtVideoFirstLoaded = true;

  var STORAGE_KEY = "ofc_yt_video_first";
  var BRIDGE_URL = "http://127.0.0.1:4255";
  var enabled = true;
  try {
    var saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "0") {
      enabled = false;
    }
  } catch (e) {}

  var STYLE_ID = "ofc-yt-video-first-style";
  var BAR_ID = "ofc-yt-video-first-bar";
  var BLANK_IMG = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";

  var CSS_TEXT = [
    "/* OFC-Net Wave 16 Video-First: kill animations, blur, and off-video chrome */",
    "*, *::before, *::after { animation: none !important; transition: none !important; backdrop-filter: none !important; box-shadow: none !important; }",
    "#secondary, #related, #comments, ytd-comments, #chat, ytd-live-chat-frame,",
    "ytd-merch-shelf-renderer, ytd-engagement-panel-section-list-renderer,",
    "#masthead-ad, ytd-banner-promo-renderer, ytd-player-legacy-desktop-watch-ads-renderer,",
    ".ytp-ce-element, .ytp-endscreen-content, .ytp-cards-teaser, .ytp-paid-content-overlay,",
    "tp-yt-paper-dialog, ytd-popup-container, #ticket-shelf, ytd-video-secondary-info-renderer,",
    "ytd-rich-grid-renderer, ytd-watch-next-secondary-results-renderer, #below #comments {",
    "  display: none !important;",
    "  visibility: hidden !important;",
    "}",
    "ytd-watch-flexy #columns, ytd-watch-flexy #primary { max-width: 100% !important; width: 100% !important; padding: 0 !important; margin: 0 !important; }",
    "ytd-watch-flexy #player, #player-theater-container, #movie_player {",
    "  width: 100% !important; max-width: 100% !important; min-height: 70vh !important;",
    "}",
    "#movie_player video { width: 100% !important; height: auto !important; max-height: 85vh !important; }"
  ].join("\n");

  // Wave 16: Block telemetry, ads, AND heavy below-the-fold APIs/thumbnails/avatars on /watch
  var BLOCK_API_RE = /\/(api\/stats\/(qoe|atr|watchtime|playback)|youtubei\/v1\/(log_event|next|browse|guide|reel|notification)|ptracking|pagead\/|generate_204|error_204)/i;
  var BLOCK_IMG_RE = /(i\.ytimg\.com\/vi|yt3\.ggpht\.com|yt3\.googleusercontent\.com|doubleclick\.net|googlesyndication\.com|google-analytics\.com)/i;

  var origBeacon = typeof navigator !== "undefined" && navigator.sendBeacon
    ? navigator.sendBeacon.bind(navigator)
    : null;
  var origFetch = typeof window.fetch === "function" ? window.fetch.bind(window) : null;
  var origXhrOpen = window.XMLHttpRequest && window.XMLHttpRequest.prototype.open;
  var origXhrSend = window.XMLHttpRequest && window.XMLHttpRequest.prototype.send;
  var origRAF = typeof window.requestAnimationFrame === "function"
    ? window.requestAnimationFrame.bind(window)
    : null;

  function isWatchPage() {
    try {
      return /^\/watch\b/.test(String(window.location.pathname || ""));
    } catch (e) {
      return false;
    }
  }

  function getVideoId() {
    try {
      var q = String(window.location.search || "");
      var m = q.match(/[?&]v=([A-Za-z0-9_-]{11})/);
      return m ? m[1] : "";
    } catch (e) {
      return "";
    }
  }

  function isBlockedUrl(u) {
    if (!enabled || !isWatchPage() || !u) return false;
    var s = String(u);
    return BLOCK_API_RE.test(s) || BLOCK_IMG_RE.test(s);
  }

  // Drop telemetry beacons immediately
  if (origBeacon) {
    navigator.sendBeacon = function (url, data) {
      if (isBlockedUrl(url)) return true;
      return origBeacon(url, data);
    };
  }

  // Short-circuit fetch() for blocked APIs / recommendations / comments / ads
  if (origFetch) {
    window.fetch = function (input, init) {
      var url = typeof input === "string" ? input : (input && input.url) || "";
      if (isBlockedUrl(url)) {
        var isNext = /youtubei\/v1\/(next|browse|guide)/i.test(String(url));
        var body = isNext ? "{}" : "";
        var status = isNext ? 200 : 204;
        var hdrs = isNext ? { "Content-Type": "application/json" } : {};
        return Promise.resolve(new Response(body, { status: status, headers: hdrs }));
      }
      return origFetch(input, init);
    };
  }

  // Short-circuit XMLHttpRequest for blocked URLs
  if (origXhrOpen && origXhrSend) {
    window.XMLHttpRequest.prototype.open = function (method, url) {
      this._ofcBlocked = isBlockedUrl(url);
      if (this._ofcBlocked) {
        return origXhrOpen.call(this, method, "about:blank", true);
      }
      return origXhrOpen.apply(this, arguments);
    };
    window.XMLHttpRequest.prototype.send = function () {
      if (this._ofcBlocked) return;
      return origXhrSend.apply(this, arguments);
    };
  }

  // Throttle non-video requestAnimationFrame callbacks while <video> plays
  if (origRAF) {
    var rafPending = [];
    var rafTimer = null;
    window.requestAnimationFrame = function (cb) {
      if (!enabled || !isWatchPage()) return origRAF(cb);
      var v = document.querySelector("video");
      if (!v || v.paused || v.ended) return origRAF(cb);
      rafPending.push(cb);
      if (!rafTimer) {
        rafTimer = window.setTimeout(function () {
          rafTimer = null;
          var batch = rafPending;
          rafPending = [];
          var ts = (window.performance && performance.now) ? performance.now() : Date.now();
          for (var i = 0; i < batch.length; i++) {
            try { batch[i](ts); } catch (e) {}
          }
        }, 250);
      }
      return rafPending.length;
    };
  }

  // Wave 16: Actively prune below-the-fold DOM & neuter off-player <img> loads
  // (CSS display:none still downloads images and runs RuleHash::EnumerateAllRules!)
  var PRUNE_SEL = [
    "#comments", "ytd-comments", "#secondary", "#related",
    "ytd-watch-next-secondary-results-renderer", "#chat", "ytd-live-chat-frame",
    "ytd-merch-shelf-renderer", "#masthead-ad", "ytd-banner-promo-renderer",
    "ytd-player-legacy-desktop-watch-ads-renderer"
  ].join(",");

  var pruneQueued = false;
  function pruneStorm() {
    pruneQueued = false;
    if (!enabled || !isWatchPage()) return;
    try {
      var nodes = document.querySelectorAll(PRUNE_SEL);
      for (var i = 0; i < nodes.length; i++) {
        if (nodes[i] && nodes[i].parentNode) {
          nodes[i].parentNode.removeChild(nodes[i]);
        }
      }
      var imgs = document.querySelectorAll("img");
      for (var j = 0; j < imgs.length; j++) {
        var img = imgs[j];
        if (img.closest && img.closest("#movie_player")) continue;
        var src = img.getAttribute("src") || "";
        if (src && BLOCK_IMG_RE.test(src)) {
          img.setAttribute("src", BLANK_IMG);
          img.removeAttribute("srcset");
        }
      }
    } catch (e) {}
  }

  function schedulePrune() {
    if (pruneQueued || !enabled || !isWatchPage()) return;
    pruneQueued = true;
    window.setTimeout(pruneStorm, 250);
  }

  var observer = null;
  function startObserver() {
    if (observer || !document.documentElement || typeof MutationObserver !== "function") return;
    try {
      observer = new MutationObserver(schedulePrune);
      observer.observe(document.documentElement, { childList: true, subtree: true });
    } catch (e) {}
  }

  function applyStyle() {
    var root = document.head || document.documentElement;
    if (!root) return;
    var el = document.getElementById(STYLE_ID);
    if (enabled && isWatchPage()) {
      if (!el) {
        el = document.createElement("style");
        el.id = STYLE_ID;
        el.type = "text/css";
        el.textContent = CSS_TEXT;
        root.appendChild(el);
      }
      pruneStorm();
      startObserver();
    } else if (el && el.parentNode) {
      el.parentNode.removeChild(el);
    }
  }

  var _reqSeq = 0;
  function sendBridgePlay(payload, onDone) {
    var hasRelay = false;
    try {
      hasRelay = Boolean(
        document.documentElement &&
        document.documentElement.getAttribute("data-ofc-vidplay-relay") === "1"
      );
    } catch (e) {}

    if (hasRelay) {
      var reqId = "yt-" + Date.now() + "-" + (++_reqSeq);
      var settled = false;
      var timer = null;
      var listener = function (ev) {
        if (settled) return;
        try {
          var data = JSON.parse(String((ev && ev.detail) || "{}"));
          if (data.id !== reqId) return;
          settled = true;
          if (timer) window.clearTimeout(timer);
          document.removeEventListener("ofc-vidplay-response", listener, false);
          onDone(data.status || 0);
        } catch (e) {}
      };
      document.addEventListener("ofc-vidplay-response", listener, false);
      timer = window.setTimeout(function () {
        if (settled) return;
        settled = true;
        document.removeEventListener("ofc-vidplay-response", listener, false);
        onDone(504);
      }, 42000);
      try {
        var cev = document.createEvent("CustomEvent");
        var reqPayload = { id: reqId, v: payload.v, max_width: payload.max_width || 640 };
        cev.initCustomEvent("ofc-vidplay-request", false, false, JSON.stringify(reqPayload));
        document.dispatchEvent(cev);
        return;
      } catch (e) {
        if (timer) window.clearTimeout(timer);
        document.removeEventListener("ofc-vidplay-response", listener, false);
      }
    }

    // Fallback: direct loopback XHR (UXP exempts 127.0.0.1 from mixed-content blocking).
    var xhr = new XMLHttpRequest();
    var target = BRIDGE_URL + "/play?v=" + encodeURIComponent(payload.v || "") + "&max_width=" + (payload.max_width || 640);
    (origXhrOpen || xhr.open).call(xhr, "GET", target, true);
    xhr.timeout = 40000;
    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4) return;
      onDone(xhr.status || 0);
    };
    (origXhrSend || xhr.send).call(xhr);
  }

  function launchExternal(btn) {
    var vid = getVideoId();
    if (!vid) {
      btn.textContent = "No Video ID";
      return;
    }
    btn.textContent = "Opening External...";
    // Pause in-browser video so OFC-Net drops to ~0% CPU
    try {
      var v = document.querySelector("video");
      if (v) v.pause();
    } catch (e) {}
    sendBridgePlay({ v: vid, max_width: 640 }, function (status) {
      if (status === 200) {
        btn.textContent = "Playing in ofc-vidplay";
      } else {
        btn.textContent = "External Err (" + status + ")";
      }
      window.setTimeout(function () { btn.textContent = "Pop Out (ofc-vidplay)"; }, 3000);
    });
  }

  function mountBar() {
    if (!document.body || document.getElementById(BAR_ID)) return;
    var bar = document.createElement("div");
    bar.id = BAR_ID;
    bar.style.cssText =
      "position:fixed;right:12px;bottom:12px;z-index:2147483647;" +
      "display:flex;gap:6px;align-items:center;";

    var extBtn = document.createElement("button");
    extBtn.type = "button";
    extBtn.textContent = "Pop Out (ofc-vidplay)";
    extBtn.style.cssText =
      "padding:6px 10px;border-radius:6px;border:1px solid #10b981;" +
      "background:#064e3b;color:#d1fae5;font:bold 11px/1.2 sans-serif;" +
      "cursor:pointer;opacity:0.92;";
    extBtn.addEventListener("click", function () { launchExternal(extBtn); });

    var vfBtn = document.createElement("button");
    vfBtn.type = "button";
    vfBtn.style.cssText =
      "padding:6px 10px;border-radius:6px;border:1px solid #38bdf8;" +
      "background:#0f172a;color:#e0f2fe;font:bold 11px/1.2 sans-serif;" +
      "cursor:pointer;opacity:0.88;";
    function syncLabel() {
      vfBtn.textContent = enabled ? "Storm Shield: ON" : "Storm Shield: OFF";
      vfBtn.style.borderColor = enabled ? "#38bdf8" : "#64748b";
    }
    vfBtn.addEventListener("click", function () {
      enabled = !enabled;
      try { window.localStorage.setItem(STORAGE_KEY, enabled ? "1" : "0"); } catch (e) {}
      applyStyle();
      syncLabel();
    });
    syncLabel();

    bar.appendChild(extBtn);
    bar.appendChild(vfBtn);
    document.body.appendChild(bar);
  }

  applyStyle();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      if (isWatchPage()) {
        applyStyle();
        mountBar();
      }
    }, false);
  } else if (isWatchPage()) {
    mountBar();
  }
  window.addEventListener("yt-navigate-finish", function () {
    if (isWatchPage()) {
      applyStyle();
      mountBar();
    }
  }, false);
  window.setTimeout(function () {
    if (isWatchPage()) {
      applyStyle();
      mountBar();
    }
  }, 1500);
})();
