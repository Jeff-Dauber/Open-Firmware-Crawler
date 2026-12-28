// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.
// ==UserScript==
// @name         OFC-Net YouTube Native H.264 Optimizer
// @namespace    internal-userscripts
// @description  Pure in-browser YouTube optimizer (v3.1.0): on youtube.com (MWEB iPad Safari UA), disables MSE globals so player-plasma falls straight through to HTMLMediaElement.canPlayType() and plays progressive itag=18 H.264+AAC MP4 directly on YouTube's native <video> with zero SABR/UMP 62s cutoff, zero :4255 bridge, zero DOM swapping, and zero popout buttons.
// @match        *://*.youtube.com/*
// @match        *://youtube.com/*
// @grant        none
// @run-at       document-start
// ==/UserScript==
(function () {
  "use strict";
  if (window.__ofcYtNativeOptLoaded) return;
  window.__ofcYtNativeOptLoaded = true;

  var host = "";
  try { host = String((window.location && window.location.hostname) || "").toLowerCase(); } catch (e) {}
  var isStudio = (host === "studio.youtube.com");
  var pageWin = window.wrappedJSObject || window;

  // 1. Hide MediaSource / WebKitMediaSource / ManagedMediaSource ONLY on youtube.com
  //    (excluding studio.youtube.com) so MWEB player-plasma HT(a) falls through to
  //    HTMLMediaElement.canPlayType() and binds progressive itag=18 H.264+AAC MP4
  //    directly on <video> with HTTP Range seeking and zero 62s SABR/UMP cutoff.
  if (!isStudio) {
    var mseKeys = ["MediaSource", "WebKitMediaSource", "ManagedMediaSource"];
    for (var mi = 0; mi < mseKeys.length; mi++) {
      var k = mseKeys[mi];
      try {
        Object.defineProperty(pageWin, k, {
          value: undefined,
          writable: true,
          configurable: true
        });
      } catch (e) {
        try { pageWin[k] = undefined; } catch (e2) {}
      }
    }
  }

  // 2. Reject VP8/VP9/AV1/WebM/Opus/Theora MIME queries natively so H.264+AAC MP4 wins.
  function shouldRejectMime(mime) {
    if (!mime) return false;
    var s = String(mime).toLowerCase();
    if (/(vp8|vp9|vp09|av01|av1|webm|opus|theora)/.test(s)) return true;
    var fps = /framerate\s*=\s*(\d+(?:\.\d+)?)/.exec(s);
    if (fps && parseFloat(fps[1]) > 31) return true;
    var w = /width\s*=\s*(\d+)/.exec(s);
    if (w && parseInt(w[1], 10) > 854) return true;
    var h = /height\s*=\s*(\d+)/.exec(s);
    if (h && parseInt(h[1], 10) > 480) return true;
    return false;
  }

  try {
    var HME = pageWin.HTMLMediaElement;
    if (HME && HME.prototype && typeof HME.prototype.canPlayType === "function" && !HME.prototype.canPlayType.__ofcWrapped) {
      var origCanPlay = HME.prototype.canPlayType;
      var wrappedCPT = function (mime) {
        if (shouldRejectMime(mime)) return "";
        return origCanPlay.apply(this, arguments);
      };
      wrappedCPT.__ofcWrapped = true;
      HME.prototype.canPlayType = wrappedCPT;
    }
  } catch (e) {}

  // 3. Block inline <video>.play() on non-watch pages (stops homepage hover preview decode).
  function isWatchRoute() {
    try { return /^\/(watch|shorts|embed)\b/.test(String(window.location.pathname || "")); } catch (e) { return false; }
  }
  try {
    var HME2 = pageWin.HTMLMediaElement;
    if (HME2 && HME2.prototype && typeof HME2.prototype.play === "function" && !HME2.prototype.play.__ofcYtPlayGuard) {
      var origPlay = HME2.prototype.play;
      var wrappedPlay = function () {
        if (!isWatchRoute() && this && this.tagName === "VIDEO") {
          try { this.pause(); } catch (ep) {}
          return (typeof pageWin.Promise === "function" && pageWin.Promise.resolve) ? pageWin.Promise.resolve() : undefined;
        }
        return origPlay.apply(this, arguments);
      };
      wrappedPlay.__ofcYtPlayGuard = true;
      HME2.prototype.play = wrappedPlay;
    }
  } catch (e) {}

  // 4. Lightweight CSS: kill #cinematics blur canvas, hover video previews, and ad slots only.
  //    Never hides #secondary/#comments and never overrides player display or native controls.
  var STYLE_ID = "ofc-yt-native-opt-style";
  var CSS_TEXT = [
    "#cinematics, ytd-watch-flexy #cinematics, ytd-watch-flexy [id=\"cinematics\"], #cinematics-container,",
    "ytd-video-preview, #video-preview, ytd-thumbnail-overlay-loading-preview-renderer,",
    "#mouseover-overlay, ytd-moving-thumbnail-renderer, #hover-overlays,",
    "#masthead-ad, ytd-ad-slot-renderer, ytd-in-feed-ad-layout-renderer,",
    "ytd-promoted-sparkles-web-renderer, ytd-promoted-video-renderer,",
    "ytd-banner-promo-renderer, ytd-player-legacy-desktop-watch-ads-renderer,",
    "ytm-promoted-sparkles-web-renderer, ytm-companion-ad-renderer, .ad-showing .video-ads {",
    "  display: none !important; visibility: hidden !important; pointer-events: none !important;",
    "}"
  ].join("\n");

  function injectStyle() {
    var root = document.head || document.documentElement;
    if (!root || document.getElementById(STYLE_ID)) return;
    var el = document.createElement("style");
    el.id = STYLE_ID;
    el.type = "text/css";
    el.textContent = CSS_TEXT;
    root.appendChild(el);
  }
  injectStyle();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", injectStyle, false);
  }
})();
