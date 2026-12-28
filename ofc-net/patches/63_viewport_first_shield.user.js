// ==UserScript==
// @name         OFC-Net Viewport-First & Shield Stubs
// @description  W26 v2.0 site-agnostic viewport-first engine: universal
//               IntersectionObserver rootMargin clamp, off-screen img/picture/
//               iframe lazy deferral beyond 1.5x viewport height, heavy-doc
//               (>1500 nodes) top-level section/article folding beyond 2.5x
//               viewport height with automatic scroll unfold, and safe no-op
//               CMP/ad globals only when absent.
// @version      2.2.0
// ==/UserScript==

(function () {
  "use strict";
  if (typeof window === "undefined" || window.__ofcViewportShieldInstalled) {
    return;
  }
  window.__ofcViewportShieldInstalled = true;

  var host = "";
  try {
    host = String((window.location && window.location.hostname) || "").toLowerCase();
  } catch (e) {}

  // OFC-Net v2.28.3: Bypass DOM/iframe/scroll/MutationObserver passes on interactive
  // web apps (Gmail, Google Accounts/Calendar/Drive/Docs, Outlook, iCloud) where
  // deferred RPC/auth iframes or MO reflow storms cause 20-70s interactive hangs.
  var INTERACTIVE_APP_EXACT = {
    "mail.google.com": 1,
    "accounts.google.com": 1,
    "contacts.google.com": 1,
    "calendar.google.com": 1,
    "drive.google.com": 1,
    "docs.google.com": 1,
    "ogs.google.com": 1,
    "chat.google.com": 1,
    "outlook.live.com": 1,
    "icloud.com": 1,
    "www.icloud.com": 1,
    "youtube.com": 1,
    "www.youtube.com": 1,
    "m.youtube.com": 1,
    "music.youtube.com": 1
  };
  if (INTERACTIVE_APP_EXACT[host]) {
    window.__ofcViewportShield = { version: "2.3.0", host: host, bypassed: true, reason: "interactive_app" };
    return;
  }

  var HEAVY_DOC_NODE_THRESHOLD = 1500;
  var IMG_DEFER_FACTOR = 1.5;
  var BLOCK_FOLD_FACTOR = 2.5;
  var RESTORE_MARGIN_PX = 700;
  var IO_MAX_PX = 300;
  var IO_CLAMP_PX = 200;
  var IO_MAX_PCT = 20;
  var IO_CLAMP_PCT = 15;
  var MAX_HERO_IMGS = 12;

  var stats = {
    version: "2.3.0",
    host: host,
    heavyDoc: false,
    domNodes: 0,
    ioClamped: 0,
    imgsKept: 0,
    imgsDeferred: 0,
    imgsRestored: 0,
    sourcesDeferred: 0,
    sourcesRestored: 0,
    iframesDeferred: 0,
    iframesRestored: 0,
    videosPaused: 0,
    autoplayBlocked: 0,
    blocksFolded: 0,
    blocksUnfolded: 0,
    passes: 0
  };
  window.__ofcViewportShield = stats;

  // -------------------------------------------------------------------------
  // 0. General transient-gesture autoplay guard (100% site-agnostic).
  //    Keeps UXP media.autoplay.enabled=true so async MSE/SABR play() works
  //    after a real user click (15s grace window) or on dedicated single-video
  //    watch routes, while stopping landing-page autoplay floods (e.g. CNN's
  //    104 concurrent streams).
  // -------------------------------------------------------------------------
  var lastGestureTs = 0;
  var GESTURE_GRACE_MS = 15000;
  var isLoopback = (host === "127.0.0.1" || host === "localhost" || host === "::1");
  function markGesture() { lastGestureTs = Date.now(); }
  try {
    var gEvents = ["mousedown", "mouseup", "click", "pointerdown", "keydown", "touchstart"];
    for (var ge = 0; ge < gEvents.length; ge++) {
      document.addEventListener(gEvents[ge], markGesture, true);
    }
  } catch (e) {}

  function isDedicatedWatchRoute() {
    try {
      var p = String((window.location && window.location.pathname) || "");
      return /^\/(watch|embed|shorts|live)\b/i.test(p);
    } catch (e) {
      return false;
    }
  }

  function countPlayingVideos() {
    var cnt = 0;
    try {
      var vs = document.querySelectorAll("video");
      for (var i = 0; i < vs.length; i++) {
        if (vs[i] && !vs[i].paused && !vs[i].ended && vs[i].readyState >= 1) cnt++;
      }
    } catch (e) {}
    return cnt;
  }

  try {
    var pageWin = window.wrappedJSObject || window;
    var mediaProto = pageWin.HTMLMediaElement && pageWin.HTMLMediaElement.prototype;
    if (mediaProto && typeof mediaProto.play === "function" && !mediaProto.__ofcAutoplayGuard) {
      var origMediaPlay = mediaProto.play;
      var guardedPlay = function () {
        try {
          var isLocal = isLoopback;
          var isDirectBridge = false;
          try {
            var elSrc = String((this && ((this.getAttribute && this.getAttribute("src")) || this.currentSrc || this.src)) || "");
            isDirectBridge = !!(this && (this.id === "ofc-direct-video" || /^http:\/\/127\.0\.0\.1:4255\//i.test(elSrc)));
          } catch (edb) {}
          if (isDirectBridge) {
            return origMediaPlay.apply(this, arguments);
          }
          var hasGesture = (Date.now() - lastGestureTs) <= GESTURE_GRACE_MS;
          var inPlayer = false;
          try { inPlayer = !!(this && this.closest && this.closest("#movie_player, #player")); } catch (ec) {}
          var watchOk = (isDedicatedWatchRoute() || inPlayer) && countPlayingVideos() < 2;
          if (!isLocal && !hasGesture && !watchOk) {
            try { this.preload = "none"; } catch (ep1) {}
            try { if (this.tagName === "VIDEO" || this.tagName === "AUDIO") this.pause(); } catch (ep2) {}
            stats.autoplayBlocked++;
            if (typeof pageWin.Promise === "function" && pageWin.Promise.resolve) {
              return pageWin.Promise.resolve();
            }
            return undefined;
          }
        } catch (eg) {}
        return origMediaPlay.apply(this, arguments);
      };
      mediaProto.play = guardedPlay;
      mediaProto.__ofcAutoplayGuard = true;
    }
  } catch (e) {}

  // -------------------------------------------------------------------------
  // 1. Safe no-op CMP / ad globals ONLY when absent (prevents ReferenceError
  //    after pre-connect Necko abort of third-party tracker/CMP hosts).
  // -------------------------------------------------------------------------
  try {
    if (typeof window.OneTrust === "undefined") {
      window.OneTrust = {
        Init: function () {},
        LoadBanner: function () {},
        ToggleInfoDisplay: function () {},
        Close: function () {},
        AllowAll: function () {},
        RejectAll: function () {},
        OnConsentChanged: function () {},
        IsAlertBoxClosed: function () { return true; },
        IsAlertBoxClosedAndValid: function () { return true; },
        GetDomainData: function () { return { Groups: [] }; }
      };
    }
    if (typeof window.OptanonWrapper === "undefined") {
      window.OptanonWrapper = function () {};
    }
    if (typeof window.tp === "undefined") {
      window.tp = [];
      window.tp.push = function () { return 0; };
    }
    if (typeof window._sf_async_config === "undefined") {
      window._sf_async_config = {};
    }
    if (typeof window.googletag === "undefined") {
      window.googletag = {
        cmd: [],
        pubads: function () {
          return {
            enableSingleRequest: function () {},
            collapseEmptyDivs: function () {},
            setTargeting: function () { return this; },
            addEventListener: function () { return this; },
            disableInitialLoad: function () {},
            refresh: function () {},
            getSlots: function () { return []; }
          };
        },
        defineSlot: function () {
          return { addService: function () { return this; }, setTargeting: function () { return this; } };
        },
        defineOutOfPageSlot: function () { return null; },
        enableServices: function () {},
        display: function () {},
        destroySlots: function () {}
      };
      window.googletag.cmd.push = function () { return 0; };
    }
    if (typeof window.pbjs === "undefined") {
      window.pbjs = { que: [], requestBids: function () {}, addAdUnits: function () {}, setConfig: function () {}, getAdserverTargeting: function () { return {}; } };
      window.pbjs.que.push = function () { return 0; };
    }
    if (typeof window.apstag === "undefined") {
      window.apstag = { init: function () {}, fetchBids: function (_c, cb) { if (typeof cb === "function") cb([]); }, setDisplayBids: function () {} };
    }
    if (typeof window.dataLayer === "undefined") { window.dataLayer = []; window.dataLayer.push = function () { return 0; }; }
    if (typeof window.gtag === "undefined") { window.gtag = function () {}; }
    if (typeof window.fbq === "undefined") { window.fbq = function () {}; }
    if (typeof window._cbq === "undefined") { window._cbq = []; window._cbq.push = function () { return 0; }; }
    if (typeof window.COMSCORE === "undefined") { window.COMSCORE = { beacon: function () {} }; }
    if (typeof window._taboola === "undefined") { window._taboola = []; window._taboola.push = function () { return 0; }; }
    if (typeof window.OBR === "undefined") { window.OBR = { extern: { researchWidget: function () {}, renderSpaWidgets: function () {} } }; }
    if (typeof window.FAVE === "undefined") {
      var noopPlayer = {
        on: function () { return noopPlayer; },
        off: function () { return noopPlayer; },
        play: function () {},
        pause: function () {},
        mute: function () {},
        unmute: function () {},
        getVideoObj: function () { return {}; }
      };
      window.FAVE = {
        settings: { freewheel: {}, server: {} },
        player: {
          configs: {},
          attach: function () { return noopPlayer; },
          getInstance: function () { return noopPlayer; }
        },
        loaded: (typeof Promise === "function" && Promise.resolve) ? Promise.resolve(true) : true
      };
    }
  } catch (e) {}

  // -------------------------------------------------------------------------
  // 2. Universal IntersectionObserver rootMargin clamp (> 300px -> 200px;
  //    positive % > 20 -> 15%; leave negative margins untouched).
  // -------------------------------------------------------------------------
  try {
    var NativeIO = window.IntersectionObserver;
    if (typeof NativeIO === "function" && !NativeIO.__ofcClamped) {
      var clampMargin = function (raw) {
        if (typeof raw !== "string") {
          return raw;
        }
        var parts = raw.trim().split(/\s+/);
        var changed = false;
        for (var i = 0; i < parts.length; i++) {
          var m = /^([+]?)(\d+(?:\.\d+)?)(px|%)$/i.exec(parts[i]);
          if (!m) {
            continue;
          }
          var val = parseFloat(m[2]);
          var unit = m[3].toLowerCase();
          if (unit === "px" && val > IO_MAX_PX) {
            parts[i] = IO_CLAMP_PX + "px";
            changed = true;
          } else if (unit === "%" && val > IO_MAX_PCT) {
            parts[i] = IO_CLAMP_PCT + "%";
            changed = true;
          }
        }
        if (changed) {
          stats.ioClamped++;
          return parts.join(" ");
        }
        return raw;
      };

      var WrappedIO = function (callback, options) {
        var opts = options;
        try {
          if (options && typeof options === "object" && typeof options.rootMargin === "string") {
            var nextMargin = clampMargin(options.rootMargin);
            if (nextMargin !== options.rootMargin) {
              opts = Object.assign({}, options, { rootMargin: nextMargin });
            }
          }
        } catch (e) {
          opts = options;
        }
        return new NativeIO(callback, opts);
      };
      WrappedIO.prototype = NativeIO.prototype;
      WrappedIO.__ofcClamped = true;
      window.IntersectionObserver = WrappedIO;
    }
  } catch (e) {}

  // -------------------------------------------------------------------------
  // Helpers
  // -------------------------------------------------------------------------
  var PLACEHOLDER_IMG = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";

  var mutating = false;
  var pendingPass = false;
  var heroKeptCount = 0;
  var deferredImgs = [];
  function pruneDetachedDeferredImgs() {
    if (!deferredImgs.length) return;
    var alive = [];
    for (var i = 0; i < deferredImgs.length; i++) {
      var im = deferredImgs[i];
      if (im && im.parentNode && im.getAttribute("data-ofc-deferred") === "1") {
        alive.push(im);
      }
    }
    deferredImgs = alive;
  }
  var deferredIframes = [];
  var deferredVideos = [];
  var foldedBlocks = []; // { el, origDisplay, origDocTop }
  var scrollTimer = null;

  function getViewportHeight() {
    try {
      var h = window.innerHeight || (document.documentElement && document.documentElement.clientHeight) || 0;
      return h > 0 ? h : 900;
    } catch (e) {
      return 900;
    }
  }

  function getScrollY() {
    try {
      return window.pageYOffset ||
        (document.documentElement && document.documentElement.scrollTop) ||
        (document.body && document.body.scrollTop) ||
        0;
    } catch (e) {
      return 0;
    }
  }

  function isSameOriginHost(urlStr) {
    if (!urlStr || /^data:|^blob:|^about:|^javascript:/i.test(urlStr)) {
      return true;
    }
    try {
      var a = document.createElement("a");
      a.href = urlStr;
      var h = String(a.hostname || "").toLowerCase();
      if (!h || h === host) {
        return true;
      }
      var parts = host.split(".");
      if (parts.length >= 2) {
        var root = parts.slice(-2).join(".");
        if (h === root || h.slice(-(root.length + 1)) === "." + root) {
          return true;
        }
      }
    } catch (e) {}
    return false;
  }

  function hasProtectedDescendant(el) {
    if (!el || !el.querySelector) {
      return false;
    }
    try {
      if (el.id === "player" || el.id === "movie_player") {
        return true;
      }
      if (el.querySelector("video, audio, header, nav, main, #player, #movie_player")) {
        return true;
      }
    } catch (e) {}
    return false;
  }

  function isInsideProtectedLandmark(el) {
    try {
      if (!el || !el.parentNode) {
        return false;
      }
      var p = el.parentNode;
      while (p && p.nodeType === 1) {
        var tag = p.tagName ? p.tagName.toUpperCase() : "";
        if (tag === "HEADER" || tag === "NAV" || tag === "MAIN") {
          return true;
        }
        if (p.id === "movie_player" || p.id === "player") {
          return true;
        }
        p = p.parentNode;
      }
    } catch (e) {}
    return false;
  }

  function isInsideFoldedBlock(el) {
    try {
      return !!(el && el.closest && el.closest("[data-ofc-folded='1']"));
    } catch (e) {
      return false;
    }
  }

  // -------------------------------------------------------------------------
  // 3. Universal off-screen <img>, <picture><source>, and <iframe> deferral
  // -------------------------------------------------------------------------
  function deferImageAndSources(img) {
    if (!img || img.getAttribute("data-ofc-deferred") === "1") {
      return;
    }
    var src = img.getAttribute("src") || "";
    var srcset = img.getAttribute("srcset") || "";
    var parent = img.parentNode;
    var isPicture = parent && parent.tagName && parent.tagName.toUpperCase() === "PICTURE";
    var hasSrcToDefer = (src && !/^data:/i.test(src)) || !!srcset;
    var sources = [];
    if (isPicture && parent.querySelectorAll) {
      sources = parent.querySelectorAll("source[srcset]");
    }
    if (!hasSrcToDefer && sources.length === 0) {
      return;
    }

    img.setAttribute("data-ofc-deferred", "1");
    try { img.setAttribute("decoding", "async"); } catch (e) {}

    for (var i = 0; i < sources.length; i++) {
      var s = sources[i];
      if (s.getAttribute("data-ofc-deferred") === "1") {
        continue;
      }
      var sset = s.getAttribute("srcset");
      if (sset) {
        s.setAttribute("data-ofc-srcset", sset);
        s.setAttribute("data-ofc-deferred", "1");
        s.removeAttribute("srcset");
        stats.sourcesDeferred++;
      }
    }

    if (srcset) {
      img.setAttribute("data-ofc-srcset", srcset);
      img.removeAttribute("srcset");
    }
    if (src && !/^data:/i.test(src)) {
      img.setAttribute("data-ofc-src", src);
      img.setAttribute("src", PLACEHOLDER_IMG);
    }
    stats.imgsDeferred++;
    deferredImgs.push(img);
  }

  function restoreImageAndSources(img) {
    if (!img || img.getAttribute("data-ofc-deferred") !== "1") {
      return;
    }
    // Restore order: <source srcset> -> img.srcset -> img.src
    var parent = img.parentNode;
    if (parent && parent.tagName && parent.tagName.toUpperCase() === "PICTURE" && parent.querySelectorAll) {
      var sources = parent.querySelectorAll("source[data-ofc-deferred='1']");
      for (var i = 0; i < sources.length; i++) {
        var s = sources[i];
        var sset = s.getAttribute("data-ofc-srcset");
        if (sset) {
          s.setAttribute("srcset", sset);
          s.removeAttribute("data-ofc-srcset");
          stats.sourcesRestored++;
        }
        s.removeAttribute("data-ofc-deferred");
      }
    }
    var origSrcset = img.getAttribute("data-ofc-srcset");
    if (origSrcset) {
      img.setAttribute("srcset", origSrcset);
      img.removeAttribute("data-ofc-srcset");
    }
    var origSrc = img.getAttribute("data-ofc-src");
    if (origSrc) {
      img.setAttribute("src", origSrc);
      img.removeAttribute("data-ofc-src");
    }
    img.setAttribute("data-ofc-deferred", "0");
    stats.imgsRestored++;
  }

  function isProtectedIframeHost(urlStr) {
    try {
      var a = document.createElement("a");
      a.href = urlStr;
      var h = String(a.hostname || "").toLowerCase();
      if (!h) return true;
      var suffix = ["google.com", "gstatic.com", "googleusercontent.com", "youtube.com", "apple.com", "icloud.com", "live.com"];
      for (var i = 0; i < suffix.length; i++) {
        var s = suffix[i];
        if (h === s || h.slice(-(s.length + 1)) === "." + s) return true;
      }
    } catch (e) {}
    return false;
  }

  function deferIframe(fr) {
    if (!fr || fr.getAttribute("data-ofc-deferred") === "1") {
      return;
    }
    var src = fr.getAttribute("src") || "";
    if (!src || /^about:|^javascript:/i.test(src)) {
      return;
    }
    if (isSameOriginHost(src) || isProtectedIframeHost(src)) {
      return;
    }
    // Never defer hidden/small RPC/auth/messaging iframes (prevents 30-60s postMessage timeouts).
    try {
      var st = window.getComputedStyle ? window.getComputedStyle(fr) : null;
      if (st && (st.display === "none" || st.visibility === "hidden")) {
        return;
      }
      var r = fr.getBoundingClientRect ? fr.getBoundingClientRect() : null;
      if (r && (r.width < 200 || r.height < 150)) {
        return;
      }
    } catch (e) {}
    fr.setAttribute("data-ofc-deferred", "1");
    fr.setAttribute("data-ofc-src", src);
    fr.setAttribute("src", "about:blank");
    stats.iframesDeferred++;
    deferredIframes.push(fr);
  }

  function restoreIframe(fr) {
    if (!fr || fr.getAttribute("data-ofc-deferred") !== "1") {
      return;
    }
    var orig = fr.getAttribute("data-ofc-src");
    if (orig) {
      fr.setAttribute("src", orig);
      fr.removeAttribute("data-ofc-src");
    }
    fr.setAttribute("data-ofc-deferred", "0");
    stats.iframesRestored++;
  }

  // -------------------------------------------------------------------------
  // 4. Universal heavy-document off-screen block folding (> 1500 DOM nodes)
  //    Folds top-level <section> / <article> blocks whose top is > 2.5x
  //    viewport height. Never folds header, nav, main, or media containers.
  // -------------------------------------------------------------------------
  function unfoldEntry(entry) {
    var el = entry && entry.el;
    if (!el || el.getAttribute("data-ofc-folded") !== "1") {
      return;
    }
    el.setAttribute("data-ofc-unfolded", "1");
    el.style.display = entry.origDisplay || "";
    el.removeAttribute("data-ofc-orig-display");
    el.setAttribute("data-ofc-folded", "0");
    stats.blocksUnfolded++;
    if (el.querySelectorAll) {
      var imgs = el.querySelectorAll("img[data-ofc-deferred='1']");
      for (var i = 0; i < imgs.length; i++) {
        restoreImageAndSources(imgs[i]);
      }
      var frames = el.querySelectorAll("iframe[data-ofc-deferred='1']");
      for (var j = 0; j < frames.length; j++) {
        restoreIframe(frames[j]);
      }
    }
  }

  function unfoldAllBlocks() {
    while (foldedBlocks.length > 0) {
      unfoldEntry(foldedBlocks.shift());
    }
  }

  function foldHeavyDocBlocks(ih, scrollY) {
    if (!document.querySelectorAll || !document.getElementsByTagName) {
      return;
    }
    var nodeCount = document.getElementsByTagName("*").length;
    stats.domNodes = nodeCount;
    if (nodeCount <= HEAVY_DOC_NODE_THRESHOLD) {
      stats.heavyDoc = false;
      return;
    }
    stats.heavyDoc = true;

    var foldThreshold = scrollY + ih * BLOCK_FOLD_FACTOR;
    var candidates = document.querySelectorAll("section, article");
    // Read phase: batch getBoundingClientRect() before any style mutation (prevents O(N^2) reflow)
    var toProcess = [];
    for (var i = 0; i < candidates.length; i++) {
      var el = candidates[i];
      if (!el || el.getAttribute("data-ofc-folded") !== null) continue;
      var tag = el.tagName ? el.tagName.toUpperCase() : "";
      if (tag === "HEADER" || tag === "NAV" || tag === "MAIN") continue;
      if (el.parentNode && el.parentNode.closest && el.parentNode.closest("section, article")) continue;
      if (isInsideProtectedLandmark(el) || hasProtectedDescendant(el)) {
        toProcess.push({ el: el, protect: true, docTop: 0 });
        continue;
      }
      var rect = el.getBoundingClientRect();
      if (rect.height <= 40) continue;
      toProcess.push({ el: el, protect: false, docTop: rect.top + scrollY });
    }
    // Write phase
    var kept = 0;
    for (var pi = 0; pi < toProcess.length; pi++) {
      var item = toProcess[pi];
      if (item.protect || kept < 2 || item.docTop <= foldThreshold) {
        if (!item.protect) kept++;
        item.el.setAttribute("data-ofc-folded", "0");
      } else {
        var origDisplay = item.el.style ? (item.el.style.display || "") : "";
        item.el.setAttribute("data-ofc-orig-display", origDisplay);
        item.el.setAttribute("data-ofc-folded", "1");
        if (item.el.style) item.el.style.display = "none";
        foldedBlocks.push({ el: item.el, origDisplay: origDisplay, origDocTop: item.docTop });
        stats.blocksFolded++;
      }
    }
  }

  // -------------------------------------------------------------------------
  // 5. Viewport pass & scroll restore pass
  // -------------------------------------------------------------------------
  function runViewportPass(allowFold) {
    if (mutating) {
      return;
    }
    mutating = true;
    try {
      stats.passes++;
      pruneDetachedDeferredImgs();
      var ih = getViewportHeight();
      var scrollY = getScrollY();
      var deferLimit = scrollY + ih * IMG_DEFER_FACTOR;

      if (allowFold) {
        foldHeavyDocBlocks(ih, scrollY);
      }

      if (document.querySelectorAll) {
        var allowImgDefer = (document.readyState !== "loading");
        var imgs = allowImgDefer ? document.querySelectorAll("img") : [];
        for (var i = 0; i < imgs.length; i++) {
          var img = imgs[i];
          if (img.getAttribute("data-ofc-deferred") !== null) {
            continue;
          }
          var w = img.width || parseInt(img.getAttribute("width") || "0", 10) || 0;
          var h = img.height || parseInt(img.getAttribute("height") || "0", 10) || 0;
          if (w > 0 && w <= 24 && h > 0 && h <= 24) {
            img.setAttribute("data-ofc-deferred", "0");
            continue;
          }
          if (isInsideFoldedBlock(img)) {
            deferImageAndSources(img);
            continue;
          }
          if (img.closest && img.closest("video, audio, #movie_player")) {
            img.setAttribute("data-ofc-deferred", "0");
            stats.imgsKept++;
            continue;
          }
          var rect = img.getBoundingClientRect();
          var docTop = rect.top + scrollY;
          if (docTop < (scrollY + ih)) {
            try {
              if (img.getAttribute("decoding") !== "async") {
                img.setAttribute("decoding", "async");
              }
            } catch (e) {}
            img.setAttribute("data-ofc-deferred", "0");
            heroKeptCount++;
            stats.imgsKept++;
          } else if (heroKeptCount < MAX_HERO_IMGS && docTop < deferLimit) {
            try {
              if (img.getAttribute("decoding") !== "async") {
                img.setAttribute("decoding", "async");
              }
            } catch (e) {}
            img.setAttribute("data-ofc-deferred", "0");
            heroKeptCount++;
            stats.imgsKept++;
          } else if (docTop >= deferLimit) {
            deferImageAndSources(img);
          } else {
            img.setAttribute("data-ofc-deferred", "0");
            stats.imgsKept++;
          }
        }

        var iframes = document.querySelectorAll("iframe");
        for (var j = 0; j < iframes.length; j++) {
          var fr = iframes[j];
          if (fr.getAttribute("data-ofc-deferred") !== null) {
            continue;
          }
          var frect = fr.getBoundingClientRect();
          var fdocTop = frect.top + scrollY;
          if (fdocTop >= deferLimit || isInsideFoldedBlock(fr)) {
            deferIframe(fr);
          } else {
            fr.setAttribute("data-ofc-deferred", "0");
          }
        }

        // General off-screen <video> pause/preload-cap (never touches #movie_player / #player)
        var vids = document.querySelectorAll("video, audio");
        for (var vIdx = 0; vIdx < vids.length; vIdx++) {
          var vid = vids[vIdx];
          if (!vid || vid.getAttribute("data-ofc-vid-deferred") === "1") {
            continue;
          }
          if (vid.closest && vid.closest("#movie_player, #player")) {
            continue;
          }
          var vrect = vid.getBoundingClientRect();
          var vdocTop = vrect.top + scrollY;
          var ungestured = !isLoopback && (Date.now() - lastGestureTs) > GESTURE_GRACE_MS;
          if (vdocTop >= deferLimit || isInsideFoldedBlock(vid) || (ungestured && !isDedicatedWatchRoute())) {
            vid.setAttribute("data-ofc-vid-deferred", "1");
            try { vid.preload = "none"; } catch (e) {}
            try { if (!vid.paused) vid.pause(); } catch (e) {}
            stats.videosPaused++;
            deferredVideos.push(vid);
          }
        }
      }
    } catch (e) {
      // ignore
    } finally {
      mutating = false;
    }
  }

  function runScrollRestorePass() {
    if (mutating) {
      return;
    }
    mutating = true;
    try {
      var ih = getViewportHeight();
      var scrollY = getScrollY();
      var restoreLimit = ih + RESTORE_MARGIN_PX;

      // Auto-unfold folded blocks as user scrolls near the fold or document bottom.
      if (foldedBlocks.length > 0) {
        var docH = Math.max(
          (document.documentElement && document.documentElement.scrollHeight) || 0,
          (document.body && document.body.scrollHeight) || 0
        );
        var nearBottom = docH > 0 && (scrollY + ih) >= (docH - ih);
        var unfoldThreshold = scrollY + ih * 2.0;
        var remainingBlocks = [];
        var unfoldedAny = false;
        for (var b = 0; b < foldedBlocks.length; b++) {
          var entry = foldedBlocks[b];
          if (!entry || !entry.el || !entry.el.parentNode || entry.el.getAttribute("data-ofc-folded") !== "1") {
            continue;
          }
          if (entry.origDocTop <= unfoldThreshold || (nearBottom && !unfoldedAny)) {
            unfoldEntry(entry);
            unfoldedAny = true;
          } else {
            remainingBlocks.push(entry);
          }
        }
        foldedBlocks = remainingBlocks;
      }

      // Restore deferred images within RESTORE_MARGIN_PX of viewport
      var remainingImgs = [];
      for (var i = 0; i < deferredImgs.length; i++) {
        var img = deferredImgs[i];
        if (!img || !img.parentNode || img.getAttribute("data-ofc-deferred") !== "1") {
          continue;
        }
        if (isInsideFoldedBlock(img)) {
          remainingImgs.push(img);
          continue;
        }
        var rect = img.getBoundingClientRect();
        if (rect.top === 0 && rect.bottom === 0 && rect.width === 0 && rect.height === 0) {
          remainingImgs.push(img);
          continue;
        }
        if (rect.top <= restoreLimit && rect.bottom >= -RESTORE_MARGIN_PX) {
          restoreImageAndSources(img);
        } else {
          remainingImgs.push(img);
        }
      }
      deferredImgs = remainingImgs;

      // Restore deferred iframes within RESTORE_MARGIN_PX of viewport
      var remainingFrames = [];
      for (var j = 0; j < deferredIframes.length; j++) {
        var fr = deferredIframes[j];
        if (!fr || !fr.parentNode || fr.getAttribute("data-ofc-deferred") !== "1") {
          continue;
        }
        if (isInsideFoldedBlock(fr)) {
          remainingFrames.push(fr);
          continue;
        }
        var frect = fr.getBoundingClientRect();
        if (frect.top === 0 && frect.bottom === 0 && frect.width === 0 && frect.height === 0) {
          remainingFrames.push(fr);
          continue;
        }
        if (frect.top <= restoreLimit && frect.bottom >= -RESTORE_MARGIN_PX) {
          restoreIframe(fr);
        } else {
          remainingFrames.push(fr);
        }
      }
      deferredIframes = remainingFrames;

      // Restore deferred video preload when scrolled near viewport
      var remainingVids = [];
      for (var k = 0; k < deferredVideos.length; k++) {
        var vd = deferredVideos[k];
        if (!vd || !vd.parentNode || vd.getAttribute("data-ofc-vid-deferred") !== "1") {
          continue;
        }
        if (isInsideFoldedBlock(vd)) {
          remainingVids.push(vd);
          continue;
        }
        var vdrect = vd.getBoundingClientRect();
        if (vdrect.top <= restoreLimit && vdrect.bottom >= -RESTORE_MARGIN_PX) {
          vd.setAttribute("data-ofc-vid-deferred", "0");
          try { vd.preload = "metadata"; } catch (e) {}
        } else {
          remainingVids.push(vd);
        }
      }
      deferredVideos = remainingVids;
    } catch (e) {
      // ignore
    } finally {
      mutating = false;
    }
  }

  function schedulePass(allowFold) {
    if (pendingPass) {
      return;
    }
    pendingPass = true;
    var cb = function () {
      pendingPass = false;
      runViewportPass(allowFold);
    };
    if (typeof window.requestAnimationFrame === "function") {
      window.requestAnimationFrame(cb);
    } else {
      window.setTimeout(cb, 0);
    }
  }

  var LOADING_PASS_MIN_ELS = 150;
  var LOADING_PASS_INTERVAL_MS = 2500;
  var lastLoadingPassTs = 0;
  var loadingTimer = null;

  function maybeRunLoadingPass() {
    if (document.readyState !== "loading" || !document.body) return;
    var now = Date.now();
    if (now - lastLoadingPassTs < LOADING_PASS_INTERVAL_MS) return;
    var elCount = 0;
    try { elCount = document.body.getElementsByTagName("*").length; } catch (e) {}
    if (elCount < LOADING_PASS_MIN_ELS) return;
    lastLoadingPassTs = now;
    schedulePass(true);
  }

  if (document.readyState === "loading") {
    loadingTimer = window.setInterval(function () {
      if (document.readyState !== "loading") {
        if (loadingTimer) {
          window.clearInterval(loadingTimer);
          loadingTimer = null;
        }
        return;
      }
      maybeRunLoadingPass();
    }, LOADING_PASS_INTERVAL_MS);
    document.addEventListener("DOMContentLoaded", function () {
      if (loadingTimer) {
        window.clearInterval(loadingTimer);
        loadingTimer = null;
      }
      schedulePass(true);
      window.setTimeout(function () { schedulePass(true); runScrollRestorePass(); }, 300);
      window.setTimeout(runScrollRestorePass, 1000);
      window.setTimeout(runScrollRestorePass, 2500);
    }, false);
    window.addEventListener("load", function () {
      if (loadingTimer) {
        window.clearInterval(loadingTimer);
        loadingTimer = null;
      }
      schedulePass(true);
      runScrollRestorePass();
    }, false);
  } else {
    schedulePass(true);
    runScrollRestorePass();
  }

  var resizeTimer = null;
  window.addEventListener("resize", function () {
    if (resizeTimer) {
      return;
    }
    resizeTimer = window.setTimeout(function () {
      resizeTimer = null;
      runScrollRestorePass();
    }, 200);
  }, false);

  window.addEventListener("scroll", function () {
    if (scrollTimer) {
      return;
    }
    scrollTimer = window.setTimeout(function () {
      scrollTimer = null;
      runScrollRestorePass();
    }, 100);
  }, true);

  window.addEventListener("hashchange", unfoldAllBlocks, false);
  window.addEventListener("beforeprint", unfoldAllBlocks, false);

  try {
    if (typeof window.MutationObserver === "function") {
      var moTimer = null;
      var mo = new window.MutationObserver(function (mutations) {
        if (mutating || moTimer) {
          return;
        }
        if (document.readyState === "loading") {
          var nowTs = Date.now();
          if (nowTs - lastLoadingPassTs < LOADING_PASS_INTERVAL_MS) {
            return;
          }
          var bodyEls = 0;
          try { bodyEls = document.body ? document.body.getElementsByTagName("*").length : 0; } catch (e) {}
          if (bodyEls < LOADING_PASS_MIN_ELS) {
            return;
          }
        }
        var hasAddedEl = false;
        if (mutations && mutations.length) {
          for (var i = 0; i < mutations.length; i++) {
            var added = mutations[i].addedNodes;
            if (!added) continue;
            for (var j = 0; j < added.length; j++) {
              if (added[j] && added[j].nodeType === 1) {
                hasAddedEl = true;
                break;
              }
            }
            if (hasAddedEl) break;
          }
        }
        if (!hasAddedEl) {
          return;
        }
        var moDelay = document.readyState === "loading" ? LOADING_PASS_INTERVAL_MS : 1250;
        moTimer = window.setTimeout(function () {
          moTimer = null;
          if (document.readyState === "loading") {
            lastLoadingPassTs = Date.now();
          }
          runViewportPass(document.readyState !== "complete");
        }, moDelay);
      });
      var attachMO = function () {
        if (document.body) {
          mo.observe(document.body, { childList: true, subtree: true });
        }
      };
      if (document.body) {
        attachMO();
      } else {
        document.addEventListener("DOMContentLoaded", attachMO, false);
      }
      // OFC-Net v2.28.3: Disconnect MutationObserver 4s after window.load so
      // interactive clicks/popups never trigger full-DOM getBoundingClientRect reflow storms.
      window.addEventListener("load", function () {
        window.setTimeout(function () {
          try { if (mo) mo.disconnect(); } catch (ed) {}
          if (moTimer) { window.clearTimeout(moTimer); moTimer = null; }
        }, 4000);
      }, false);
    }
  } catch (e) {}
})();
