/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */

if (typeof Cc === "undefined") {
  var Cc = Components.classes;
}
if (typeof Ci === "undefined") {
  var Ci = Components.interfaces;
}
if (typeof Cu === "undefined") {
  var Cu = Components.utils;
}

const { Services } = Cu.import("resource://gre/modules/Services.jsm", {});
const { XPCOMUtils } = Cu.import("resource://gre/modules/XPCOMUtils.jsm", {});

const PREF_ENABLED = "browser.internal-userscripts.enabled";
const PREF_SHIELD_ENABLED = "ofc.net.shield.enabled";
const PREF_SHIELD_JS_FALLBACK = "ofc.net.shield.js_fallback";
const PREF_SHIELD_DEBUG = "ofc.net.shield.debug";
const PREF_VIEWPORT_FIRST = "ofc.net.viewport_first.enabled";
const PREF_AUTO_PORT = "ofc.net.automation.port";

// OFC-Net W22: Frame script loaded into all tabs (including remote e10s plugin-container)
// for deterministic DOM / video / hover / click automation via http://127.0.0.1:4256.
const AUTO_FRAME_SCRIPT_URI =
  "data:application/javascript;charset=utf-8," +
  encodeURIComponent(
    '(function(){' +
    'var Cc=Components.classes,Ci=Components.interfaces;' +
    'function getWinUtils(w){try{return w.QueryInterface(Ci.nsIInterfaceRequestor).getInterface(Ci.nsIDOMWindowUtils);}catch(e){return null;}}' +
    'function collectMedia(doc){' +
    '  var videos=[],audios=[];' +
    '  try{' +
    '    var vs=doc.querySelectorAll("video");' +
    '    for(var i=0;i<vs.length;i++){' +
    '      var v=vs[i]; var wv=v.wrappedJSObject||v; var r=null;' +
    '      try{var br=v.getBoundingClientRect();r={x:Math.round(br.left),y:Math.round(br.top),w:Math.round(br.width),h:Math.round(br.height)};}catch(e){}' +
    '      var buf=[];try{for(var b=0;b<v.buffered.length;b++){buf.push([+v.buffered.start(b).toFixed(2),+v.buffered.end(b).toFixed(2)]);}}catch(e){}' +
    '      var err=null;try{if(v.error)err={code:v.error.code,msg:String(v.error.message||"")};}catch(e){}' +
    '      videos.push({' +
    '        id:String(v.id||""),cls:String(v.className||"").slice(0,60),' +
    '        src:String(v.getAttribute("src")||"").slice(0,180),' +
    '        currentSrc:String(v.currentSrc||"").slice(0,180),' +
    '        paused:!!v.paused,ended:!!v.ended,muted:!!v.muted,volume:+Number(v.volume||0).toFixed(2),' +
    '        readyState:v.readyState,networkState:v.networkState,' +
    '        currentTime:+Number(v.currentTime||0).toFixed(3),duration:(isFinite(v.duration)?+v.duration.toFixed(2):-1),' +
    '        videoWidth:v.videoWidth||0,videoHeight:v.videoHeight||0,' +
    '        mozDecodedFrames:wv.mozDecodedFrames||0,mozParsedFrames:wv.mozParsedFrames||0,' +
    '        mozPaintedFrames:wv.mozPaintedFrames||0,mozPresentedFrames:wv.mozPresentedFrames||0,' +
    '        mozHasAudio:(typeof wv.mozHasAudio==="boolean"?wv.mozHasAudio:null),' +
    '        mozChannels:wv.mozChannels||0,mozSampleRate:wv.mozSampleRate||0,' +
    '        buffered:buf,error:err,rect:r' +
    '      });' +
    '    }' +
    '    var aus=doc.querySelectorAll("audio");' +
    '    for(var j=0;j<aus.length;j++){' +
    '      var a=aus[j];audios.push({src:String(a.currentSrc||"").slice(0,180),paused:!!a.paused,muted:!!a.muted,currentTime:+Number(a.currentTime||0).toFixed(3)});' +
    '    }' +
    '  }catch(e){}' +
    '  var imgStats={total:0,loaded:0,maxW:0,mqCount:0,hqCount:0,otherLarge:0,samples:[]};' +
    '  try{' +
    '    var imgs=doc.querySelectorAll("img"); imgStats.total=imgs.length;' +
    '    for(var k=0;k<imgs.length;k++){' +
    '      var im=imgs[k]; var nw=im.naturalWidth||0; var isrc=String(im.currentSrc||im.src||"");' +
    '      if(nw>0)imgStats.loaded++; if(nw>imgStats.maxW)imgStats.maxW=nw;' +
    '      if(isrc.indexOf("/mqdefault")>=0)imgStats.mqCount++;' +
    '      if(isrc.indexOf("/hq720")>=0||isrc.indexOf("/maxresdefault")>=0||isrc.indexOf("/sddefault")>=0)imgStats.hqCount++;' +
    '      if(nw>=1000)imgStats.otherLarge++;' +
    '      if(imgStats.samples.length<8 && isrc.indexOf("ytimg.com")>=0){imgStats.samples.push({nw:nw,nh:im.naturalHeight||0,src:isrc.slice(0,120)});}' +
    '    }' +
    '  }catch(e){}' +
    '  var domCount=0;try{domCount=doc.getElementsByTagName("*").length;}catch(e){}' +
    '  var vpShield=null;try{var wv0=doc.defaultView;var ww0=(wv0&&wv0.wrappedJSObject)||wv0;if(ww0&&ww0.__ofcViewportShield){vpShield=JSON.parse(JSON.stringify(ww0.__ofcViewportShield));}}catch(e){vpShield=null;}' +
    '  var navTiming=null;try{var pw=doc.defaultView;var pf=pw&&pw.performance;if(pf&&pf.timing&&pf.timing.navigationStart){var pt=pf.timing;var ns=pt.navigationStart;var rcnt=0;try{if(pf.getEntriesByType){rcnt=(pf.getEntriesByType("resource")||[]).length;}}catch(er){}navTiming={dclMs:(pt.domContentLoadedEventEnd>ns?pt.domContentLoadedEventEnd-ns:-1),loadMs:(pt.loadEventEnd>ns?pt.loadEventEnd-ns:-1),domInteractiveMs:(pt.domInteractive>ns?pt.domInteractive-ns:-1),resourceCount:rcnt};}}catch(en){navTiming=null;}' +
    '  return {url:String(doc.location&&doc.location.href||""),title:String(doc.title||"").slice(0,120),readyState:String(doc.readyState||""),domNodes:domCount,scrollY:Math.round(doc.defaultView?doc.defaultView.scrollY||0:0),videos:videos,audios:audios,images:imgStats,viewportShield:vpShield,navTiming:navTiming};' +
    '}' +
    'function waitHover(doc,el,t0,cb){' +
    '  var tries=0; function check(){' +
    '    var hit=false; try{hit=el.matches(":hover");}catch(e){}' +
    '    if(hit||tries>=30){cb(hit,Date.now()-t0);return;}' +
    '    tries++; doc.defaultView.setTimeout(check,5);' +
    '  }' +
    '  doc.defaultView.setTimeout(check,0);' +
    '}' +
    'addMessageListener("OFCAuto:Cmd",function(msg){' +
    '  var d=msg.data||{}; var reqId=String(d.id||""); var action=String(d.action||"video_state");' +
    '  function reply(ok,result,err){sendAsyncMessage("OFCAuto:Res",{id:reqId,ok:!!ok,result:result||null,error:err||null});}' +
    '  try{' +
    '    var win=content; var doc=win&&win.document;' +
    '    if(!win||!doc){reply(false,null,"no_document");return;}' +
    '    if(action==="video_state"){' +
    '      reply(true,collectMedia(doc),null);' +
    '    }else if(action==="play_unmuted"){' +
    '      var mp=null;try{mp=(doc.getElementById("movie_player")||{}).wrappedJSObject||doc.getElementById("movie_player");}catch(e){}' +
    '      var mpInfo={found:!!mp};' +
    '      try{if(mp&&typeof mp.unMute==="function"){mp.unMute();mpInfo.unMuted=true;}}catch(e){}' +
    '      try{if(mp&&typeof mp.setVolume==="function"){mp.setVolume(100);mpInfo.vol=100;}}catch(e){}' +
    '      try{if(mp&&typeof mp.playVideo==="function"){mp.playVideo();mpInfo.playVideo=true;}}catch(e){}' +
    '      var v=doc.querySelector("#movie_player video")||doc.querySelector("video");' +
    '      if(v){' +
    '        try{v.muted=false;v.volume=1.0;}catch(e){}' +
    '        var wu=getWinUtils(win);' +
    '        try{var br=v.getBoundingClientRect();if(wu&&br.width>40&&br.height>40){var cx=br.left+br.width/2,cy=br.top+br.height/2;wu.sendMouseEvent("mousemove",cx,cy,0,0,0);if(v.paused){wu.sendMouseEvent("mousedown",cx,cy,0,1,0);wu.sendMouseEvent("mouseup",cx,cy,0,1,0);}}}catch(e){}' +
    '        try{var p=v.play();if(p&&typeof p.catch==="function")p.catch(function(){});}catch(e){}' +
    '      }' +
    '      win.setTimeout(function(){var st=collectMedia(doc);st.moviePlayer=mpInfo;reply(true,st,null);},600);' +
    '    }else if(action==="hover_sweep"){' +
    '      var sel=String(d.selector||"ytd-rich-item-renderer a#thumbnail, ytd-video-renderer a#thumbnail, a[href*=\\"/watch\\"]");' +
    '      var maxN=Math.min(Math.max(parseInt(d.count||12,10)||12,1),30);' +
    '      var delayMs=Math.min(Math.max(parseInt(d.delayMs||120,10)||120,20),1000);' +
    '      var nodes=doc.querySelectorAll(sel); var targets=[];' +
    '      var vh=win.innerHeight||800, vw=win.innerWidth||1280;' +
    '      for(var i=0;i<nodes.length&&targets.length<maxN;i++){' +
    '        var el=nodes[i]; var br=el.getBoundingClientRect();' +
    '        if(br.width>=40&&br.height>=24&&br.bottom>60&&br.top<vh-20&&br.right>20&&br.left<vw-20){targets.push(el);}' +
    '      }' +
    '      var wu=getWinUtils(win); var results=[]; var idx=0;' +
    '      function step(){' +
    '        if(idx>=targets.length){' +
    '          var hits=results.filter(function(r){return r.hovered;}).length;' +
    '          var lats=results.filter(function(r){return r.hovered;}).map(function(r){return r.ms;});' +
    '          var avg=lats.length?+(lats.reduce(function(a,b){return a+b;},0)/lats.length).toFixed(1):-1;' +
    '          var mx=lats.length?Math.max.apply(null,lats):-1;' +
    '          reply(true,{tested:results.length,hoveredCount:hits,avgLatencyMs:avg,maxLatencyMs:mx,samples:results,media:collectMedia(doc)},null);' +
    '          return;' +
    '        }' +
    '        var el=targets[idx++]; var br=el.getBoundingClientRect();' +
    '        var x=Math.round(br.left+br.width/2), y=Math.round(br.top+br.height/2);' +
    '        var t0=Date.now();' +
    '        try{if(wu)wu.sendMouseEvent("mousemove",x,y,0,0,0);}catch(e){}' +
    '        waitHover(doc,el,t0,function(hit,ms){' +
    '          results.push({x:x,y:y,tag:el.tagName,href:String(el.getAttribute("href")||"").slice(0,80),hovered:hit,ms:ms});' +
    '          win.setTimeout(step,delayMs);' +
    '        });' +
    '      }' +
    '      step();' +
    '    }else if(action==="click_selector"){' +
    '      var el=doc.querySelector(String(d.selector||""));' +
    '      if(!el){reply(false,null,"selector_not_found");return;}' +
    '      try{el.scrollIntoView({block:"center"});}catch(e){try{el.scrollIntoView(true);}catch(e2){}}' +
    '      var br=el.getBoundingClientRect();' +
    '      var x=Math.round(br.left+br.width/2), y=Math.round(br.top+br.height/2);' +
    '      var wu=getWinUtils(win);' +
    '      if(wu){wu.sendMouseEvent("mousemove",x,y,0,0,0);wu.sendMouseEvent("mousedown",x,y,0,1,0);wu.sendMouseEvent("mouseup",x,y,0,1,0);}' +
    '      else{el.click();}' +
    '      reply(true,{clicked:true,x:x,y:y,tag:el.tagName,href:String(el.getAttribute&&el.getAttribute("href")||"").slice(0,120)},null);' +
    '    }else if(action==="eval"){' +
    '      var wobj=win.wrappedJSObject||win;' +
    '      var res=wobj.eval(String(d.code||"null"));' +
    '      var safe=null;try{safe=JSON.parse(JSON.stringify(res));}catch(e){safe=String(res);}' +
    '      reply(true,{value:safe},null);' +
    '    }else if(action==="pending_requests"){' +
    '      var reqs=[];' +
    '      try{' +
    '        var ds=docShell;' +
    '        var lg=ds&&ds.QueryInterface(Ci.nsIInterfaceRequestor).getInterface(Ci.nsILoadGroup);' +
    '        if(lg&&lg.requests){' +
    '          var en=lg.requests;' +
    '          while(en.hasMoreElements()&&reqs.length<40){' +
    '            var rq=en.getNext().QueryInterface(Ci.nsIRequest);' +
    '            reqs.push({name:String(rq.name||"").slice(0,220),status:rq.status,pending:!!rq.isPending()});' +
    '          }' +
    '        }' +
    '      }catch(e){}' +
    '      reply(true,{url:String(doc.location&&doc.location.href||""),readyState:String(doc.readyState||""),count:reqs.length,requests:reqs},null);' +
    '    }else if(action==="scroll_to"){' +
    '      win.scrollTo(0,parseInt(d.y||0,10)||0);' +
    '      reply(true,{scrollY:win.scrollY||0},null);' +
    '    }else{' +
    '      reply(false,null,"unknown_action:"+action);' +
    '    }' +
    '  }catch(e){reply(false,null,String(e));}' +
    '});' +
    '})();'
  );

// OFC-Net Wave 18+: Built-in Pre-SSL Necko Ad/Tracker/Paywall Shield
// Exact allowlist is checked BEFORE blocklist suffix match so core content
// hosts are never blocked while exact tracker subdomains (e.g. lightning.cnn.com,
// z.cdp-dev.cnn.com, collector.cdp.cnn.com, alb.reddit.com) are aborted
// synchronously BEFORE DNS, TCP, or TLS/SSL handshake starts.
const SHIELD_ALLOW_EXACT = new Set([
  "cnn.com",
  "www.cnn.com",
  "edition.cnn.com",
  "lite.cnn.com",
  "media.cnn.com",
  "cdn.cnn.com",
  "i2.cdn.turner.com",
  "ix.cnn.io",
  "reddit.com",
  "www.reddit.com",
  "old.reddit.com",
  "styles.redditmedia.com",
  "preview.redd.it",
  "external-preview.redd.it",
  "i.redd.it",
  "v.redd.it",
  "youtube.com",
  "www.youtube.com",
  "m.youtube.com",
  "i.ytimg.com",
  "yt3.ggpht.com",
  "github.com",
  "gitlab.com",
  "en.wikipedia.org",
  "archive.org",
  "macintoshgarden.org",
]);

const SHIELD_ALLOW_SUFFIX = new Set([
  "googlevideo.com",
  "ytimg.com",
  "ggpht.com",
]);

const SHIELD_BLOCK_SUFFIX = new Set([
  // CNN / Reddit live-profiled tracker & telemetry subdomains (never apex!)
  "z.cdp-dev.cnn.com",
  "collector.cdp.cnn.com",
  "lightning.cnn.com",
  "registry.api.cnn.io",
  "ads.cnn.com",
  "ad.cnn.com",
  "metrics.cnn.com",
  "smetrics.cnn.com",
  "data.cnn.com",
  "agility.cnn.com",
  "audience.cnn.com",
  "audience.qa.cnn.com",
  "wopr.turnerapps.com",
  "advertising.wbd.com",
  "wbdprivacy.com",
  "wknd.ai",
  "alb.reddit.com",
  "events.reddit.com",
  "events.redditmedia.com",
  "w3-reporting.reddit.com",
  // Paywall / CMP / consent / A-B testing
  "tinypass.com",
  "piano.io",
  "onetrust.com",
  "cookielaw.org",
  "trustarc.com",
  "consensu.org",
  "didomi.io",
  "usercentrics.eu",
  "sourcepoint.com",
  "ketch.com",
  "transcend.io",
  "osano.com",
  "cookiebot.com",
  "civiccomputing.com",
  "optimizely.com",
  "livefyre.com",
  // Ad networks, exchanges, SSPs, RTB, native ads
  "doubleclick.net",
  "googlesyndication.com",
  "googletagmanager.com",
  "google-analytics.com",
  "analytics.google.com",
  "googleadservices.com",
  "adservice.google.com",
  "adnxs.com",
  "rubiconproject.com",
  "pubmatic.com",
  "openx.net",
  "casalemedia.com",
  "criteo.com",
  "criteo.net",
  "taboola.com",
  "outbrain.com",
  "zemanta.com",
  "amazon-adsystem.com",
  "adsrvr.org",
  "advertising.com",
  "adform.net",
  "smartadserver.com",
  "yieldmo.com",
  "sovrn.com",
  "lijit.com",
  "contextweb.com",
  "media.net",
  "revcontent.com",
  "mgid.com",
  "bidvertiser.com",
  "propellerads.com",
  "popads.net",
  "adroll.com",
  "bidswitch.net",
  "indexww.com",
  "3lift.com",
  "triplelift.com",
  "sharethrough.com",
  "teads.tv",
  "mediavine.com",
  "connatix.com",
  "primis.tech",
  "aniview.com",
  "spotxchange.com",
  "tremorhub.com",
  "serving-sys.com",
  "flashtalking.com",
  "innovid.com",
  "gumgum.com",
  "kargo.com",
  "nativo.com",
  "undertone.com",
  "sonobi.com",
  "rhythmone.com",
  "bounceexchange.com",
  "bouncex.net",
  // Yahoo ad/analytics subdomains (never apex yahoo.com)
  "ads.yahoo.com",
  "analytics.yahoo.com",
  "sp.analytics.yahoo.com",
  "udc.yahoo.com",
  "geo.yahoo.com",
  "gemini.yahoo.com",
  // Analytics, DMP, identity, RUM, replay, beacons
  "chartbeat.com",
  "chartbeat.net",
  "scorecardresearch.com",
  "comscore.com",
  "quantserve.com",
  "quantcount.com",
  "omtrdc.net",
  "2o7.net",
  "imrworldwide.com",
  "demdex.net",
  "krxd.net",
  "bluekai.com",
  "crwdcntrl.net",
  "exelator.com",
  "rlcdn.com",
  "liveramp.com",
  "lotame.com",
  "tapad.com",
  "dotomi.com",
  "mookie1.com",
  "turn.com",
  "agkn.com",
  "mathtag.com",
  "rfihub.com",
  "sitescout.com",
  "cxense.com",
  "permutive.com",
  "parsely.com",
  "moatads.com",
  "adsafeprotected.com",
  "doubleverify.com",
  "iasds01.com",
  "hotjar.com",
  "fullstory.com",
  "mouseflow.com",
  "crazyegg.com",
  "luckyorange.com",
  "clarity.ms",
  "mixpanel.com",
  "amplitude.com",
  "segment.io",
  "segment.com",
  "heap.io",
  "heapanalytics.com",
  "newrelic.com",
  "nr-data.net",
  "sentry.io",
  "bugsnag.com",
  "rollbar.com",
  "dynatrace.com",
  "datadoghq.com",
  "braze.com",
  "branch.io",
  "app.link",
  "onesignal.com",
  "pushwoosh.com",
  "launchdarkly.com",
  "iterable.com",
  "klaviyo.com",
  "attentivemobile.com",
  "usabilla.com",
  "qualtrics.com",
  "medallia.com",
  "sprinklr.com",
  "sharethis.com",
  "addthis.com",
  "connect.facebook.net",
  "pixel.facebook.com",
  "analytics.tiktok.com",
  "ads-twitter.com",
  "analytics.twitter.com",
  "snap.licdn.com",
  "px.ads.linkedin.com",
  "bat.bing.com",
  "ct.pinterest.com",
  "tr.snapchat.com",
]);

const SHIELD_PATH_RE = /\/(?:ads|pixel|beacon|telemetry|collect|metrics)(?:\/|$|\.)/i;
const SHIELD_DEBUG_LOG = "/private/var/tmp/ofc_shield_hosts.log";
// OFC-Net Wave 14 (e10s): literal process script ensures document-element-inserted
// observer attaches inside remote content processes (profile-after-change only fires
// in the parent chrome process). Uses a string literal to stay immune to discardSource.
const PROCESS_SCRIPT_URI =
  "data:,(function(){" +
  "try{var s=Components.classes['@internaluserscripts.mozdev.org/service;1']" +
  ".getService(Components.interfaces.nsISupports).wrappedJSObject;" +
  "if(s&&typeof s._ensureContentProcess==='function'){s._ensureContentProcess();}}" +
  "catch(e){}})();";

function InternalUserscriptsService() {
  this.wrappedJSObject = this;
  this._injectedWindows = new WeakSet();
  this._observingDocuments = false;
  this._observingRequests = false;
  this._processScriptLoaded = false;
  this._shieldStats = { allowed: 0, blocked: 0 };
  this._shieldSeenHosts = new Set();
  this._mediaStats = {
    googlevideoAllowed: 0,
    googlevideoBlockedPreview: 0,
    googlevideoBlockedAd: 0,
    anWebpBlocked: 0,
    ytThumbDownscaled: 0,
    cnnImgDownscaled: 0,
    recentEvents: [],
  };
  this._consoleLog = [];
  this._consoleListener = null;
  this._autoServer = null;
  this._autoFrameLoaded = false;
  this._autoPending = new Map();
  this._autoSeq = 0;
  this._startedAtMs = Date.now();
}

InternalUserscriptsService.prototype = {
  classDescription: "Internal Userscripts Loader",
  classID: Components.ID("{d8b4bd27-b458-4417-8dfe-3b80bb6375bc}"),
  contractID: "@internaluserscripts.mozdev.org/service;1",

  QueryInterface: XPCOMUtils.generateQI([Ci.nsIObserver]),

  _shieldHostBlocked: function (host) {
    if (!host) {
      return false;
    }
    if (SHIELD_ALLOW_EXACT.has(host)) {
      return false;
    }
    let parts = host.split(".");
    for (let i = 0; i < parts.length; i++) {
      let cand = parts.slice(i).join(".");
      if (SHIELD_BLOCK_SUFFIX.has(cand)) {
        return true;
      }
      if (SHIELD_ALLOW_SUFFIX.has(cand)) {
        return false;
      }
    }
    return false;
  },

  _logShield: function (action, host, path) {
    try {
      let key = action + ":" + host;
      if (action === "ALLOW" && this._shieldSeenHosts.has(key)) {
        return;
      }
      this._shieldSeenHosts.add(key);
      let f = Cc["@mozilla.org/file/local;1"].createInstance(Ci.nsIFile);
      f.initWithPath(SHIELD_DEBUG_LOG);
      let fo = Cc["@mozilla.org/network/file-output-stream;1"].createInstance(
        Ci.nsIFileOutputStream,
      );
      fo.init(f, 0x02 | 0x08 | 0x10, 0x1a4, 0);
      let line = action + " " + host + (path ? " " + path.slice(0, 100) : "") + "\n";
      fo.write(line, line.length);
      fo.close();
    } catch (e) {}
  },

  _handleHttpRequest: function (subject) {
    try {
      let enabled = true;
      let jsFallback = false;
      try {
        enabled = Services.prefs.getBoolPref(PREF_SHIELD_ENABLED, true);
        jsFallback = Services.prefs.getBoolPref(PREF_SHIELD_JS_FALLBACK, false);
      } catch (e) {}
      if (!enabled || !jsFallback) {
        return;
      }
      let httpChannel = subject.QueryInterface(Ci.nsIHttpChannel);
      let uri = httpChannel.URI;
      if (!uri || !(uri.schemeIs("http") || uri.schemeIs("https"))) {
        return;
      }
      // Never cancel top-level document loads!
      if (httpChannel.loadFlags & Ci.nsIChannel.LOAD_DOCUMENT_URI) {
        return;
      }
      try {
        let li = httpChannel.loadInfo;
        if (li && li.externalContentPolicyType === Ci.nsIContentPolicy.TYPE_DOCUMENT) {
          return;
        }
      } catch (e) {}

      let host = String(uri.host || "").toLowerCase().replace(/\.+$/, "");
      if (
        !host ||
        host === "127.0.0.1" ||
        host === "localhost" ||
        host === "::1" ||
        host === "[::1]"
      ) {
        return;
      }

      let rawPath = "";
      try {
        let p = String(uri.path || "");
        rawPath = p.split(/[?#]/, 1)[0];
      } catch (e) {}

      // OFC-Net Wave 19: Resolve parent document host/path for page-scoped rules
      // (blocks Stripe/GSI/OneTrust stubs on anonymous CNN pages while keeping
      // Stripe checkout, Google login, and CNN /videos/ offload 100% intact).
      let pageHost = "";
      let pagePath = "";
      // OFC-Net W22: Prefer <xul:browser>.currentURI from nsILoadContext.topFrameElement
      // so strict-origin-when-cross-origin never strips /watch -> / on cross-origin
      // googlevideo.com/videoplayback requests!
      try {
        let cb = httpChannel.notificationCallbacks;
        if (!cb && httpChannel.loadGroup) {
          cb = httpChannel.loadGroup.notificationCallbacks;
        }
        if (cb) {
          let lc = cb.getInterface(Ci.nsILoadContext);
          let tfe = lc && lc.topFrameElement;
          let curUri = tfe && tfe.currentURI;
          if (curUri && (curUri.schemeIs("http") || curUri.schemeIs("https"))) {
            pageHost = String(curUri.host || "").toLowerCase().replace(/\.+$/, "");
            pagePath = String(curUri.path || "").split(/[?#]/, 1)[0].toLowerCase();
          }
        }
      } catch (e) {}
      if (!pageHost) {
        try {
          let ref = httpChannel.referrer;
          if (ref) {
            pageHost = String(ref.host || "").toLowerCase().replace(/\.+$/, "");
            pagePath = String(ref.path || "").split(/[?#]/, 1)[0].toLowerCase();
          }
        } catch (e) {}
      }
      if (!pageHost) {
        try {
          let li2 = httpChannel.loadInfo;
          let lp = li2 && (li2.loadingPrincipal || li2.triggeringPrincipal);
          let lpUri = lp && lp.URI;
          if (lpUri && (lpUri.schemeIs("http") || lpUri.schemeIs("https"))) {
            pageHost = String(lpUri.host || "").toLowerCase().replace(/\.+$/, "");
            pagePath = String(lpUri.path || "").split(/[?#]/, 1)[0].toLowerCase();
          }
        } catch (e) {}
      }
      // If referrer only gave youtube.com with stripped "/", double-check active tab URL.
      if ((pageHost === "youtube.com" || pageHost === "www.youtube.com" || pageHost === "m.youtube.com") &&
          (!pagePath || pagePath === "/")) {
        try {
          let mw = this._getMainWin();
          let selUri = mw && mw.gBrowser && mw.gBrowser.selectedBrowser && mw.gBrowser.selectedBrowser.currentURI;
          if (selUri && selUri.host && selUri.host.toLowerCase().indexOf("youtube.com") >= 0) {
            pagePath = String(selUri.path || "").split(/[?#]/, 1)[0].toLowerCase();
          }
        } catch (e) {}
      }
      let isCnnPage = pageHost === "cnn.com" || pageHost.slice(-8) === ".cnn.com";
      let isCnnVideoPage = isCnnPage && pagePath.indexOf("/videos/") === 0;

      let debug = false;
      try {
        debug = Services.prefs.getBoolPref(PREF_SHIELD_DEBUG, false);
      } catch (e) {}

      let blockReason = "";
      let lowerPath = rawPath.toLowerCase();
      let fullPath = "";
      try {
        fullPath = String(uri.path || "");
      } catch (e) {}
      let lowerFullPath = fullPath.toLowerCase();
      let isYoutubePage =
        pageHost === "youtube.com" ||
        pageHost === "www.youtube.com" ||
        pageHost === "m.youtube.com";
      let isYoutubeWatchPage =
        isYoutubePage &&
        (pagePath.indexOf("/watch") === 0 ||
          pagePath.indexOf("/embed/") === 0 ||
          pagePath.indexOf("/shorts/") === 0 ||
          pagePath.indexOf("/live/") === 0);

      // OFC-Net W22: Record & enforce media preview/ad blocking + thumbnail downscaling
      if (host === "i.ytimg.com" && lowerPath.indexOf("/an_webp/") === 0) {
        this._mediaStats.anWebpBlocked++;
        this._recordMediaEvent("DROP_AN_WEBP", host, rawPath);
        blockReason = "yt-an-webp";
      } else if (
        (host === "googlevideo.com" || host.slice(-16) === ".googlevideo.com") &&
        lowerPath.indexOf("/videoplayback") === 0
      ) {
        let itagMatch = /[?&]itag=(\d+)/i.exec(fullPath);
        let mimeMatch = /[?&]mime=([^&]+)/i.exec(fullPath);
        let tagStr =
          (itagMatch ? "itag=" + itagMatch[1] : "itag=?") +
          (mimeMatch ? " " + decodeURIComponent(mimeMatch[1]) : "");
        if (
          lowerFullPath.indexOf("oad=") >= 0 ||
          lowerFullPath.indexOf("adformat=") >= 0
        ) {
          this._mediaStats.googlevideoBlockedAd++;
          this._recordMediaEvent("DROP_GV_AD", host, tagStr + " ref=" + pagePath);
          blockReason = "yt-gv-ad";
        } else if (isYoutubePage && !isYoutubeWatchPage) {
          this._mediaStats.googlevideoBlockedPreview++;
          this._recordMediaEvent("DROP_GV_PREVIEW", host, tagStr + " ref=" + pagePath);
          blockReason = "yt-gv-preview";
        } else {
          this._mediaStats.googlevideoAllowed++;
          this._recordMediaEvent("ALLOW_GV", host, tagStr + " ref=" + (pagePath || "<none>"));
        }
      } else if (host === "i.ytimg.com") {
        let tm = /^\/vi(?:_webp)?\/([A-Za-z0-9_-]{11})\/(maxresdefault|sddefault|hq720|hqdefault)(?:_custom_\d+)?\.(?:jpg|webp)/i.exec(rawPath);
        if (tm && typeof httpChannel.redirectTo === "function") {
          try {
            let newSpec = "https://i.ytimg.com/vi/" + tm[1] + "/mqdefault.jpg";
            httpChannel.redirectTo(Services.io.newURI(newSpec, null, null));
            this._mediaStats.ytThumbDownscaled++;
            this._recordMediaEvent("DOWNSCALE_YT", host, tm[2] + "->mqdefault " + tm[1]);
            return;
          } catch (er) {}
        }
      }

      if (blockReason) {
        // already decided by W22 media guard
      } else if (host === "registry.api.cnn.io" && isCnnVideoPage) {
        blockReason = "";
      } else if (host === "us.cnn.com" && lowerPath.indexOf("/wbdott/") === 0) {
        blockReason = "cmp-path";
      } else if (
        isCnnPage &&
        (host === "js.stripe.com" ||
          host === "m.stripe.network" ||
          (host === "accounts.google.com" && lowerPath.indexOf("/gsi/") === 0))
      ) {
        blockReason = "cnn-3p";
      } else if (this._shieldHostBlocked(host)) {
        blockReason = "host";
      } else if (
        !SHIELD_ALLOW_EXACT.has(host) &&
        !this._isAllowSuffix(host) &&
        rawPath &&
        SHIELD_PATH_RE.test(rawPath) &&
        rawPath.indexOf("/videoplayback") < 0 &&
        rawPath.indexOf("/youtubei/") < 0
      ) {
        blockReason = "path";
      }

      if (blockReason) {
        this._shieldStats.blocked++;
        if (debug) {
          this._logShield("BLOCK(" + blockReason + ")", host, rawPath);
        }
        httpChannel.cancel(Components.results.NS_BINDING_ABORTED);
      } else {
        this._shieldStats.allowed++;
        if (debug) {
          this._logShield("ALLOW", host, "");
        }
      }
    } catch (e) {}
  },

  _isAllowSuffix: function (host) {
    let parts = host.split(".");
    for (let i = 0; i < parts.length; i++) {
      if (SHIELD_ALLOW_SUFFIX.has(parts.slice(i).join("."))) {
        return true;
      }
    }
    return false;
  },

  observe: function (subject, topic, data) {
    if (topic === "profile-after-change") {
      this._startup();
    } else if (topic === "quit-application") {
      this._shutdown();
    } else if (topic === "nsPref:changed" && data === PREF_ENABLED) {
      this._updateObserverState();
    } else if (topic === "http-on-modify-request") {
      this._handleHttpRequest(subject);
    } else if (topic === "http-on-examine-response") {
      this._handleHttpResponse(subject);
    } else if (topic === "document-element-inserted") {
      let win = subject && subject.defaultView;
      if (!win) {
        return;
      }
      // OFC-Net: inject synchronously so polyfills (e.g. Intl.Segmenter,
      // ReadableStream.pipeTo) exist before inline <script> tags execute.
      this._inject(win);
    }
  },

  _emitChildConsole: function (msg, isError) {
    let text = String(msg || "").slice(0, 320);
    if (!text) return;
    if (isError) {
      try { Cu.reportError(text); } catch (er0) {}
    }
    try { dump(text + "\n"); } catch (ed) {}
    try {
      if (Services.appinfo.processType === Ci.nsIXULRuntime.PROCESS_TYPE_CONTENT && Services.cpmm) {
        Services.cpmm.sendAsyncMessage("OFCAuto:ChildConsole", { msg: text });
      } else {
        this._recordConsole(text);
      }
    } catch (ec) {
      try { this._recordConsole(text); } catch (er1) {}
    }
  },

  _loadInternalScript: function (filename, win) {
    // OFC-Net W26: Load directly into page compartment (matches the 13 working polyfills;
    // CSP-immune via loadSubScript) instead of Cu.Sandbox.
    let contentWin = (win && win.wrappedJSObject) || win;
    let doc = null;
    let hasHead = false;
    let pathname = "";
    try {
      doc = (win && win.document) || (contentWin && contentWin.document) || null;
      hasHead = !!(doc && doc.head);
      pathname = String((contentWin && contentWin.location && contentWin.location.pathname) || "");
    } catch (em) {}
    let extra = "";
    if (filename === "youtube-video-first.user.js") {
      extra = " isWatchPage=" + /^\/watch\b/.test(pathname);
    }
    let lastErr = null;
    let uris = [
      "chrome://internaluserscripts/content/bundled-scripts/" + filename,
    ];
    try {
      let greFile = Services.dirsvc.get("GreD", Ci.nsIFile);
      greFile.append("browser");
      greFile.append("internal-userscripts");
      greFile.append(filename);
      if (greFile.exists()) {
        uris.push(Services.io.newFileURI(greFile).spec);
      }
    } catch (eg) {}
    for (let i = 0; i < uris.length; i++) {
      try {
        Services.scriptloader.loadSubScript(uris[i], contentWin);
        this._emitChildConsole(
          "[OFC-USERSCRIPT-OK] " + filename + " src=" + (i === 0 ? "chrome" : "gre") +
          " hasHead=" + hasHead + extra,
          false
        );
        return true;
      } catch (e) {
        lastErr = e;
        // Only fall back to the GreD file URI when the chrome URI itself could not be opened/found;
        // otherwise a JS runtime error after setting an install guard would be masked on retry.
        let es = String(e || "");
        let isLoadErr =
          (e && (e.result === Cr.NS_ERROR_FILE_NOT_FOUND ||
                 e.result === Cr.NS_ERROR_MALFORMED_URI ||
                 e.result === Cr.NS_ERROR_FACTORY_NOT_REGISTERED)) ||
          /Error opening input stream|NS_ERROR_FILE_NOT_FOUND|Component returned failure code.*loadSubScript/i.test(es);
        if (!isLoadErr) {
          break;
        }
      }
    }
    if (lastErr) {
      this._emitChildConsole(
        "[OFC-USERSCRIPT-ERR] load(" + filename + ") hasHead=" + hasHead + extra + ": " + lastErr,
        true
      );
    }
    return false;
  },

  _handleHttpResponse: function (subject) {
    // Allow loopback http://127.0.0.1:4255 in CSP media-src / connect-src so
    // transparent in-page direct streaming works inside strict-CSP watch pages.
    try {
      let ch = subject.QueryInterface(Ci.nsIHttpChannel);
      let uri = ch && ch.URI;
      if (!uri || !(uri.schemeIs("http") || uri.schemeIs("https"))) return;
      if (!(ch.loadFlags & Ci.nsIChannel.LOAD_DOCUMENT_URI)) return;
      let host = "";
      try { host = String(uri.asciiHost || "").toLowerCase(); } catch (ehost) { return; }
      while (host.length > 0 && host.charAt(host.length - 1) === ".") {
        host = host.slice(0, -1);
      }
      if (host !== "youtube.com" && !host.endsWith(".youtube.com") &&
          host !== "youtu.be" && !host.endsWith(".youtu.be")) {
        return;
      }
      let csp = "";
      try { csp = ch.getResponseHeader("Content-Security-Policy"); } catch (eh) { return; }
      if (!csp || csp.indexOf("127.0.0.1:4255") >= 0) return;
      let origin = "http://127.0.0.1:4255";
      let policies = csp.split(",");
      let changed = false;
      for (let pi = 0; pi < policies.length; pi++) {
        let pol = policies[pi];
        if (!pol || pol.indexOf("127.0.0.1:4255") >= 0) continue;
        let parts = pol.split(";");
        let hasMedia = false;
        let hasConnect = false;
        let defaultVal = null;
        for (let i = 0; i < parts.length; i++) {
          let m = /^(\s*)(media-src|connect-src|default-src)(\s+)([\s\S]*)$/i.exec(parts[i]);
          if (!m) continue;
          let dir = m[2].toLowerCase();
          let val = m[4].replace(/(?:^|\s)'none'(?=\s|$)/gi, " ").replace(/\s+/g, " ").trim();
          if (dir === "default-src") {
            defaultVal = val;
          } else {
            if (dir === "media-src") hasMedia = true;
            if (dir === "connect-src") hasConnect = true;
            parts[i] = m[1] + m[2] + m[3] + origin + (val ? " " + val : "");
            changed = true;
          }
        }
        if (defaultVal !== null) {
          if (!hasMedia) {
            parts.push(" media-src " + origin + (defaultVal ? " " + defaultVal : ""));
            changed = true;
          }
          if (!hasConnect) {
            parts.push(" connect-src " + origin + (defaultVal ? " " + defaultVal : ""));
            changed = true;
          }
        }
        policies[pi] = parts.join(";");
      }
      let next = policies.join(",");
      if (changed && next !== csp) {
        ch.setResponseHeader("Content-Security-Policy", next, false);
      }
    } catch (e) {}
  },

  _handleVidPlayParentMsg: function (message) {
    try {
      let data = message.data || {};
      let reqId = String(data.id || "");
      let target = String(data.target || "");
      let replyMM = message.target;
      if (!/^http:\/\/127\.0\.0\.1:4255\/(?:play|prepare|status)(?:\?|$)/.test(target)) {
        if (replyMM) {
          replyMM.sendAsyncMessage("OFCVidPlay:Reply", {
            id: reqId, status: 400, ok: false, body: '{"error":"invalid_target"}'
          });
        }
        return;
      }
      let xhr = Cc["@mozilla.org/xmlextras/xmlhttprequest;1"].createInstance(Ci.nsIXMLHttpRequest);
      xhr.open("GET", target, true);
      xhr.timeout = 40000;
      let done = false;
      let sendReply = function (status, ok, body) {
        if (done) return;
        done = true;
        try {
          if (replyMM) {
            replyMM.sendAsyncMessage("OFCVidPlay:Reply", {
              id: reqId, status: status, ok: ok, body: body || ""
            });
          }
        } catch (e2) {}
      };
      xhr.onreadystatechange = function () {
        if (xhr.readyState === 4) {
          sendReply(xhr.status || 0, xhr.status === 200, String(xhr.responseText || ""));
        }
      };
      xhr.ontimeout = function () { sendReply(504, false, '{"error":"bridge_timeout"}'); };
      xhr.onerror = function () { sendReply(0, false, '{"error":"bridge_unreachable"}'); };
      xhr.send(null);
    } catch (e) {}
  },

  _recordMediaEvent: function (action, host, detail) {
    try {
      let arr = this._mediaStats.recentEvents;
      arr.push({
        t: Date.now() - this._startedAtMs,
        action: action,
        host: host,
        detail: String(detail || "").slice(0, 120),
      });
      if (arr.length > 60) {
        arr.splice(0, arr.length - 60);
      }
    } catch (e) {}
  },

  _recordConsole: function (msg) {
    try {
      let text = String(msg && msg.message ? msg.message : msg || "").slice(0, 320);
      if (!text) return;
      this._consoleLog.push({
        t: Date.now() - this._startedAtMs,
        msg: text,
      });
      if (this._consoleLog.length > 120) {
        this._consoleLog.splice(0, this._consoleLog.length - 120);
      }
    } catch (e) {}
  },

  _getMainWin: function () {
    try {
      return Services.wm.getMostRecentWindow("navigator:browser");
    } catch (e) {
      return null;
    }
  },

  _readCppShieldStats: function () {
    try {
      let cstr = Cc["@mozilla.org/supports-cstring;1"].createInstance(Ci.nsISupportsCString);
      cstr.data = "";
      Services.obs.notifyObservers(cstr, "ofc-net-read-shield-stats", "");
      if (cstr.data) {
        return JSON.parse(cstr.data);
      }
    } catch (e) {}
    return null;
  },

  _getStatusPayload: function () {
    let tabs = [];
    let mp = false;
    try {
      let win = this._getMainWin();
      if (win && win.gBrowser) {
        mp = !!win.gMultiProcessBrowser;
        let brs = win.gBrowser.browsers || [];
        let sel = win.gBrowser.selectedBrowser;
        for (let i = 0; i < brs.length; i++) {
          let b = brs[i];
          let u = "";
          let t = "";
          try { u = String((b.currentURI && b.currentURI.spec) || ""); } catch (e) {}
          try { t = String(b.contentTitle || "").slice(0, 100); } catch (e) {}
          tabs.push({
            index: i,
            selected: b === sel,
            url: u,
            title: t,
            isRemote: !!b.isRemoteBrowser || (b.getAttribute && b.getAttribute("remote") === "true"),
          });
        }
      }
    } catch (e) {}
    let cpp = this._readCppShieldStats();
    let shieldOut = cpp
      ? { allowed: cpp.allowed || 0, blocked: cpp.blocked || 0, engine: "cpp" }
      : { allowed: this._shieldStats.allowed, blocked: this._shieldStats.blocked, engine: "js" };
    let mediaOut = cpp
      ? {
          googlevideoAllowed: cpp.googlevideoAllowed || 0,
          googlevideoBlockedPreview: this._mediaStats.googlevideoBlockedPreview,
          googlevideoBlockedAd: cpp.googlevideoBlockedAd || 0,
          anWebpBlocked: cpp.anWebpBlocked || 0,
          ytThumbDownscaled: cpp.ytThumbDownscaled || 0,
          cnnImgDownscaled: cpp.cnnImgDownscaled || 0,
          engine: "cpp",
        }
      : {
          googlevideoAllowed: this._mediaStats.googlevideoAllowed,
          googlevideoBlockedPreview: this._mediaStats.googlevideoBlockedPreview,
          googlevideoBlockedAd: this._mediaStats.googlevideoBlockedAd,
          anWebpBlocked: this._mediaStats.anWebpBlocked,
          ytThumbDownscaled: this._mediaStats.ytThumbDownscaled,
          cnnImgDownscaled: this._mediaStats.cnnImgDownscaled,
          engine: "js",
        };
    return {
      ok: true,
      app: "OFC-Net",
      uptimeMs: Date.now() - this._startedAtMs,
      multiProcess: mp,
      tabs: tabs,
      shield: shieldOut,
      media: mediaOut,
      consoleCount: this._consoleLog.length,
    };
  },

  _sendHttpJson: function (transport, statusLine, obj) {
    let body = JSON.stringify(obj);
    let bodyBytes = unescape(encodeURIComponent(body));
    let resp =
      "HTTP/1.1 " + statusLine + "\r\n" +
      "Content-Type: application/json; charset=utf-8\r\n" +
      "Content-Length: " + bodyBytes.length + "\r\n" +
      "Cache-Control: no-store\r\n" +
      "Connection: close\r\n\r\n" +
      bodyBytes;
    try {
      let sis = Cc["@mozilla.org/io/string-input-stream;1"].createInstance(Ci.nsIStringInputStream);
      sis.setData(resp, resp.length);
      let os = transport.openOutputStream(0, 65536, 32);
      let sts = Cc["@mozilla.org/network/stream-transport-service;1"].getService(Ci.nsIEventTarget);
      let copier = Cc["@mozilla.org/network/async-stream-copier;1"].createInstance(Ci.nsIAsyncStreamCopier);
      copier.init(sis, os, sts, true, false, 65536, true, true);
      copier.asyncCopy({
        onStartRequest: function () {},
        onStopRequest: function () {
          try { transport.close(0); } catch (e3) {}
        },
      }, null);
    } catch (e) {
      try { dump("[OFC-AUTO] send error: " + e + "\n"); } catch (ed) {}
      try { transport.close(0); } catch (e2) {}
    }
  },

  _handleAutoRequest: function (transport, raw) {
    let self = this;
    try {
      let sep = raw.indexOf("\r\n\r\n");
      let head = sep >= 0 ? raw.slice(0, sep) : raw;
      let body = sep >= 0 ? raw.slice(sep + 4) : "";
      let firstLine = head.split("\r\n", 1)[0] || "";
      let parts = firstLine.split(" ");
      let method = (parts[0] || "GET").toUpperCase();
      let path = parts[1] || "/";
      let qIdx = path.indexOf("?");
      let query = qIdx >= 0 ? path.slice(qIdx + 1) : "";
      if (qIdx >= 0) path = path.slice(0, qIdx);

      if (path === "/status") {
        this._sendHttpJson(transport, "200 OK", this._getStatusPayload());
        return;
      }
      if (path === "/media_stats" || path === "/stats") {
        let cpp = this._readCppShieldStats();
        let shieldOut = cpp
          ? { allowed: cpp.allowed || 0, blocked: cpp.blocked || 0, engine: "cpp" }
          : { allowed: this._shieldStats.allowed, blocked: this._shieldStats.blocked, engine: "js" };
        let mediaOut = cpp
          ? {
              googlevideoAllowed: cpp.googlevideoAllowed || 0,
              googlevideoBlockedPreview: this._mediaStats.googlevideoBlockedPreview,
              googlevideoBlockedAd: cpp.googlevideoBlockedAd || 0,
              anWebpBlocked: cpp.anWebpBlocked || 0,
              ytThumbDownscaled: cpp.ytThumbDownscaled || 0,
              cnnImgDownscaled: cpp.cnnImgDownscaled || 0,
              recentEvents: this._mediaStats.recentEvents,
              engine: "cpp",
            }
          : this._mediaStats;
        this._sendHttpJson(transport, "200 OK", {
          ok: true,
          shield: shieldOut,
          media: mediaOut,
        });
        return;
      }
      if (path === "/console") {
        let out = this._consoleLog.slice();
        if (query.indexOf("clear=1") >= 0) {
          this._consoleLog = [];
        }
        this._sendHttpJson(transport, "200 OK", { ok: true, count: out.length, logs: out });
        return;
      }
      if (path === "/navigate" && method === "POST") {
        let payload = JSON.parse(body || "{}");
        let url = String(payload.url || "").trim();
        if (!url || !/^(https?|about):/i.test(url)) {
          this._sendHttpJson(transport, "400 Bad Request", { ok: false, error: "invalid_url" });
          return;
        }
        let win = this._getMainWin();
        if (!win || !win.gBrowser) {
          this._sendHttpJson(transport, "503 Service Unavailable", { ok: false, error: "no_browser_window" });
          return;
        }
        if (payload.newTab) {
          win.gBrowser.selectedTab = win.gBrowser.addTab(url);
        } else {
          win.gBrowser.selectedBrowser.loadURI(url, null, null);
        }
        this._sendHttpJson(transport, "200 OK", { ok: true, navigated: url });
        return;
      }
      if (path === "/quit" && method === "POST") {
        this._sendHttpJson(transport, "200 OK", { ok: true, quitting: true });
        try {
          let qt = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
          this._quitTimer = qt;
          qt.initWithCallback(
            { notify: function () {
                try { Services.startup.quit(Ci.nsIAppStartup.eForceQuit); } catch (eq) {}
              }
            },
            50,
            Ci.nsITimer.TYPE_ONE_SHOT
          );
        } catch (eq0) {}
        return;
      }
      if (path === "/pending_requests") {
        let win = this._getMainWin();
        if (!win || !win.gBrowser || !win.gBrowser.selectedBrowser) {
          this._sendHttpJson(transport, "503 Service Unavailable", { ok: false, error: "no_active_tab" });
          return;
        }
        let browser = win.gBrowser.selectedBrowser;
        let reqId = "auto-" + (++this._autoSeq);
        let timer = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
        let settled = false;
        let finish = function (statusLine, obj) {
          if (settled) return;
          settled = true;
          try { timer.cancel(); } catch (et) {}
          self._autoPending.delete(reqId);
          self._sendHttpJson(transport, statusLine, obj);
        };
        this._autoPending.set(reqId, finish);
        timer.initWithCallback(
          { notify: function () { finish("504 Gateway Timeout", { ok: false, error: "pending_requests_timeout" }); } },
          8000,
          Ci.nsITimer.TYPE_ONE_SHOT
        );
        browser.messageManager.sendAsyncMessage("OFCAuto:Cmd", { id: reqId, action: "pending_requests" });
        return;
      }
      if (path === "/tab_cmd" && method === "POST") {
        let payload = JSON.parse(body || "{}");
        let win = this._getMainWin();
        if (!win || !win.gBrowser || !win.gBrowser.selectedBrowser) {
          this._sendHttpJson(transport, "503 Service Unavailable", { ok: false, error: "no_active_tab" });
          return;
        }
        let browser = win.gBrowser.selectedBrowser;
        if (typeof payload.tabIndex === "number" && win.gBrowser.browsers[payload.tabIndex]) {
          browser = win.gBrowser.browsers[payload.tabIndex];
        }
        let reqId = "auto-" + (++this._autoSeq);
        let timeoutMs = Math.min(Math.max(parseInt(payload.timeoutMs || 15000, 10) || 15000, 1000), 45000);
        let timer = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
        let settled = false;
        let finish = function (statusLine, obj) {
          if (settled) return;
          settled = true;
          try { timer.cancel(); } catch (et) {}
          self._autoPending.delete(reqId);
          self._sendHttpJson(transport, statusLine, obj);
        };
        this._autoPending.set(reqId, finish);
        timer.initWithCallback(
          { notify: function () { finish("504 Gateway Timeout", { ok: false, error: "tab_cmd_timeout" }); } },
          timeoutMs,
          Ci.nsITimer.TYPE_ONE_SHOT
        );
        payload.id = reqId;
        browser.messageManager.sendAsyncMessage("OFCAuto:Cmd", payload);
        return;
      }
      this._sendHttpJson(transport, "404 Not Found", { ok: false, error: "not_found", path: path });
    } catch (e) {
      this._sendHttpJson(transport, "500 Internal Server Error", { ok: false, error: String(e) });
    }
  },

  _startAutomationServer: function () {
    if (this._autoServer) {
      return;
    }
    let self = this;
    try {
      if (Services.appinfo.processType !== Ci.nsIXULRuntime.PROCESS_TYPE_DEFAULT) {
        return;
      }
    } catch (e) {
      return;
    }
    let port = 4256;
    try {
      port = Services.prefs.getIntPref(PREF_AUTO_PORT, 4256);
    } catch (e) {}
    if (port <= 0) {
      return;
    }
    try {
      this._consoleListener = {
        observe: function (msg) { self._recordConsole(msg); },
      };
      Services.console.registerListener(this._consoleListener);
    } catch (e) {}
    try {
      if (Services.mm && !this._autoFrameLoaded) {
        this._autoResListener = function (msg) {
          let d = msg.data || {};
          let cb = self._autoPending.get(String(d.id || ""));
          if (cb) {
            cb("200 OK", { ok: !!d.ok, result: d.result, error: d.error });
          }
        };
        Services.mm.addMessageListener("OFCAuto:Res", this._autoResListener);
        Services.mm.loadFrameScript(AUTO_FRAME_SCRIPT_URI, true);
        this._autoFrameLoaded = true;
      }
    } catch (e) {}
    try {
      let srv = Cc["@mozilla.org/network/server-socket;1"].createInstance(Ci.nsIServerSocket);
      srv.init(port, true, -1); // loopbackOnly = true!
      srv.asyncListen({
        onSocketAccepted: function (serv, transport) {
          let buf = "";
          let handled = false;
          let inp = null;
          let sin = null;
          try {
            inp = transport.openInputStream(0, 0, 0);
            sin = Cc["@mozilla.org/scriptableinputstream;1"].createInstance(Ci.nsIScriptableInputStream);
            sin.init(inp);
          } catch (e) {
            try { transport.close(0); } catch (e2) {}
            return;
          }
          let pump = Cc["@mozilla.org/network/input-stream-pump;1"].createInstance(Ci.nsIInputStreamPump);
          pump.init(inp, -1, -1, 0, 0, false);
          pump.asyncRead({
            onStartRequest: function () {},
            onDataAvailable: function (req, ctx, stream, offset, count) {
              try {
                buf += sin.read(count);
                if (handled) return;
                let sep = buf.indexOf("\r\n\r\n");
                if (sep >= 0) {
                  let head = buf.slice(0, sep);
                  let m = /Content-Length:\s*(\d+)/i.exec(head);
                  let need = m ? parseInt(m[1], 10) : 0;
                  let bodyLen = buf.length - (sep + 4);
                  if (bodyLen >= need) {
                    handled = true;
                    self._handleAutoRequest(transport, buf);
                  }
                }
              } catch (e) {}
            },
            onStopRequest: function () {
              if (!handled) {
                handled = true;
                if (buf.length > 0) {
                  self._handleAutoRequest(transport, buf);
                } else {
                  try { transport.close(0); } catch (ec2) {}
                }
              }
            },
          }, null);
        },
        onStopListening: function () {},
      });
      this._autoServer = srv;
    } catch (e) {}
  },

  _startup: function () {
    Services.obs.addObserver(this, "quit-application", false);
    Services.prefs.addObserver(PREF_ENABLED, this, false);
    // OFC-Net W23: Pre-connect shield runs natively in nsHttpChannel.cpp.
    // Only register JS http-on-modify-request observer if ofc.net.shield.js_fallback=true.
    let jsFallback = false;
    try {
      jsFallback = Services.prefs.getBoolPref(PREF_SHIELD_JS_FALLBACK, false);
    } catch (e) {}
    if (jsFallback && !this._observingRequests) {
      Services.obs.addObserver(this, "http-on-modify-request", false);
      this._observingRequests = true;
    }
    try {
      if (!this._observingResponses) {
        Services.obs.addObserver(this, "http-on-examine-response", false);
        this._observingResponses = true;
      }
    } catch (e) {}
    this._updateObserverState();
    try {
      if (Services.ppmm && !this._processScriptLoaded) {
        this._vidPlayListener = (msg) => this._handleVidPlayParentMsg(msg);
        Services.ppmm.addMessageListener("OFCVidPlay:Open", this._vidPlayListener);
        this._childConsoleListener = (msg) => {
          try {
            let d = msg && msg.data;
            if (d && d.msg) {
              this._recordConsole(String(d.msg));
            }
          } catch (ec) {}
        };
        Services.ppmm.addMessageListener("OFCAuto:ChildConsole", this._childConsoleListener);
        Services.ppmm.loadProcessScript(PROCESS_SCRIPT_URI, true);
        this._processScriptLoaded = true;
      }
    } catch (e) {}
    this._startAutomationServer();
  },

  _ensureContentProcess: function () {
    if (!this._contentStarted) {
      this._contentStarted = true;
      Services.prefs.addObserver(PREF_ENABLED, this, false);
    }
    this._updateObserverState();
  },

  _shutdown: function () {
    try {
      if (this._observingRequests) {
        Services.obs.removeObserver(this, "http-on-modify-request");
        this._observingRequests = false;
      }
      if (this._observingResponses) {
        Services.obs.removeObserver(this, "http-on-examine-response");
        this._observingResponses = false;
      }
    } catch (e) {}
    try {
      Services.obs.removeObserver(this, "document-element-inserted");
    } catch (e) {}
    try {
      Services.obs.removeObserver(this, "quit-application");
    } catch (e) {}
    try {
      Services.prefs.removeObserver(PREF_ENABLED, this);
    } catch (e) {}
    try {
      if (Services.ppmm && this._processScriptLoaded) {
        if (this._vidPlayListener) {
          Services.ppmm.removeMessageListener("OFCVidPlay:Open", this._vidPlayListener);
          this._vidPlayListener = null;
        }
        if (this._childConsoleListener) {
          Services.ppmm.removeMessageListener("OFCAuto:ChildConsole", this._childConsoleListener);
          this._childConsoleListener = null;
        }
        Services.ppmm.removeDelayedProcessScript(PROCESS_SCRIPT_URI);
      }
    } catch (e) {}
    try {
      if (this._autoServer) {
        this._autoServer.close();
        this._autoServer = null;
      }
    } catch (e) {}
    try {
      if (this._consoleListener) {
        Services.console.unregisterListener(this._consoleListener);
        this._consoleListener = null;
      }
    } catch (e) {}
    try {
      if (Services.mm && this._autoFrameLoaded) {
        if (this._autoResListener) {
          Services.mm.removeMessageListener("OFCAuto:Res", this._autoResListener);
          this._autoResListener = null;
        }
        Services.mm.removeDelayedFrameScript(AUTO_FRAME_SCRIPT_URI);
        this._autoFrameLoaded = false;
      }
    } catch (e) {}
    this._observingDocuments = false;
    this._processScriptLoaded = false;
  },

  _updateObserverState: function () {
    let enabled = true;
    try {
      enabled = Services.prefs.getBoolPref(PREF_ENABLED, true);
    } catch (e) {}

    if (enabled && !this._observingDocuments) {
      Services.obs.addObserver(this, "document-element-inserted", false);
      this._observingDocuments = true;
    } else if (!enabled && this._observingDocuments) {
      try {
        Services.obs.removeObserver(this, "document-element-inserted");
      } catch (e) {}
      this._observingDocuments = false;
    }
  },

  _inject: function (win) {
    if (!Services.prefs.getBoolPref(PREF_ENABLED, true)) {
      return;
    }
    if (!win) {
      return;
    }
    let docURI = null;
    try {
      let doc = win.document;
      docURI = doc && doc.documentURIObject;
      if (
        docURI &&
        (docURI.schemeIs("chrome") ||
          docURI.schemeIs("resource") ||
          docURI.schemeIs("about"))
      ) {
        return;
      }
    } catch (e) {}
    let docHost = "";
    let isHttps = false;
    try {
      if (docURI) {
        isHttps = docURI.schemeIs("https");
        docHost = String(docURI.host || "").toLowerCase();
      }
    } catch (e) {}
    const matchesDomainList = function (host, domains) {
      if (!host) {
        return false;
      }
      for (let i = 0; i < domains.length; i++) {
        let domain = domains[i];
        if (
          host === domain ||
          host.slice(-(domain.length + 1)) === "." + domain
        ) {
          return true;
        }
      }
      return false;
    };
    let docObj = null;
    try { docObj = win.document; } catch (e) {}
    let contentWin = win.wrappedJSObject || win;
    // OFC-Net W26.2: Deduplicate on the per-navigation Document (NOT the reused
    // outer Window proxy!), otherwise every navigation after the 1st page in an
    // e10s tab silently skips ALL 13 polyfills + Viewport-First + Video-First!
    let dedupKey = docObj || contentWin;
    if (this._injectedWindows.has(dedupKey)) {
      return;
    }
    this._injectedWindows.add(dedupKey);
    let isTopWindow = true;
    try {
      isTopWindow = win === win.top;
    } catch (e) {}
    let debugLogging = false;
    try {
      debugLogging = Services.prefs.getBoolPref(
        "browser.internal-userscripts.debug",
        false,
      );
    } catch (e) {}
    let logPolyfill = function (name, source) {
      if (!isTopWindow && !debugLogging) {
        return;
      }
      try {
        if (
          contentWin.console &&
          typeof contentWin.console.info === "function"
        ) {
          let suffix = source ? " (" + source + ")" : "";
          contentWin.console.info(
            "[internal userscripts] Loaded polyfill script: " + name + suffix,
          );
        }
      } catch (e) {}
    };

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/intl-displaynames-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsIntlDisplayNamesPolyfill) {
        logPolyfill("Intl.DisplayNames", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/intl-listformat-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsIntlListFormatPolyfill) {
        logPolyfill("Intl.ListFormat", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/intl-relativetimeformat-formattoparts-polyfill.user.js",
        contentWin,
      );
      if (
        contentWin.__internalUserscriptsIntlRelativeTimeFormatFormatToPartsPolyfill
      ) {
        logPolyfill("Intl.RelativeTimeFormat.formatToParts", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/intl-segmenter-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsIntlSegmenterPolyfill) {
        logPolyfill("Intl.Segmenter", "bundled");
      }
    } catch (e) {
      // ignore
    }

    if (
      isHttps &&
      matchesDomainList(docHost, [
        "microsoft.com",
        "live.com",
        "msauth.net",
        "visualstudio.com",
      ])
    ) {
      try {
        Services.scriptloader.loadSubScript(
          "chrome://internaluserscripts/content/bundled-scripts/webauthn-microsoft-shim.user.js",
          contentWin,
        );
        if (contentWin.__internalUserscriptsWebAuthnMicrosoftShim) {
          logPolyfill("WebAuthn Microsoft unsupported shim", "bundled");
        }
      } catch (e) {
        // ignore
      }
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/elementfrompoint-finite-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsElementFromPointFinitePolyfill) {
        logPolyfill("Document.elementFromPoint finite-args shim", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/getanimations-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsGetAnimationsPolyfill) {
        logPolyfill("getAnimations", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/imagedecode-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsImageDecodePolyfill) {
        logPolyfill("HTMLImageElement.decode", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/transformstream-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsTransformStreamPolyfill) {
        logPolyfill("TransformStream", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/textencoderstream-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsTextEncoderStreamPolyfill) {
        logPolyfill("TextEncoderStream", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/textdecoderstream-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsTextDecoderStreamPolyfill) {
        logPolyfill("TextDecoderStream", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/readablestream-pipeto-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsReadableStreamPipeToPolyfill) {
        logPolyfill("ReadableStream.pipeTo", "bundled");
      }
    } catch (e) {
      // ignore
    }

    try {
      Services.scriptloader.loadSubScript(
        "chrome://internaluserscripts/content/bundled-scripts/readablestream-pipethrough-polyfill.user.js",
        contentWin,
      );
      if (contentWin.__internalUserscriptsReadableStreamPipeThroughPolyfill) {
        logPolyfill("ReadableStream.pipeThrough", "bundled");
      }
    } catch (e) {
      // ignore
    }

    // OFC-Net W26 v2.0: site-agnostic viewport-first rendering, IO rootMargin clamp,
    // off-screen img/picture/iframe deferral, heavy-doc block folding, and safe CMP stubs.
    if (isTopWindow && docURI && (isHttps || docURI.schemeIs("http"))) {
      let vfEnabled = true;
      try {
        vfEnabled = Services.prefs.getBoolPref(PREF_VIEWPORT_FIRST, true);
      } catch (e) {}
      if (vfEnabled) {
        this._loadInternalScript("viewport-first-shield.user.js", contentWin);
      }
    }

    // OFC-Net W21: Xray-safe crypto.randomUUID() polyfill (RFC 4122 v4).
    if (docURI && (isHttps || docURI.schemeIs("http"))) {
      try {
        let c = contentWin.crypto;
        if (c && typeof c.randomUUID !== "function" && typeof c.getRandomValues === "function") {
          let uuidFn = Cu.exportFunction(function randomUUID() {
            let bytes = new contentWin.Uint8Array(16);
            c.getRandomValues(bytes);
            bytes[6] = (bytes[6] & 0x0f) | 0x40;
            bytes[8] = (bytes[8] & 0x3f) | 0x80;
            let hex = "";
            for (let i = 0; i < 16; i++) {
              let b = bytes[i].toString(16);
              hex += b.length === 1 ? "0" + b : b;
              if (i === 3 || i === 5 || i === 7 || i === 9) hex += "-";
            }
            return hex;
          }, contentWin);
          Object.defineProperty(c, "randomUUID", {
            value: uuidFn,
            writable: true,
            enumerable: true,
            configurable: true
          });
        }
      } catch (e) {}
    }

    // OFC-Net Wave 16/17: chrome-privileged relay for http://127.0.0.1:4255/play
    // Bypasses site CSP (connect-src), CORS, and mixed-active-content cleanly.

    if (isTopWindow && docURI && (isHttps || docURI.schemeIs("http"))) {
      try {
        let doc = win.document;
        if (doc && doc.documentElement && !doc.documentElement.getAttribute("data-ofc-vidplay-relay")) {
          doc.documentElement.setAttribute("data-ofc-vidplay-relay", "1");
          doc.addEventListener("ofc-vidplay-request", function (ev) {
            let reqId = "";
            let replied = false;
            let reply = function (status, ok, bodyText) {
              if (replied) {
                return;
              }
              replied = true;
              try {
                let cev = doc.createEvent("CustomEvent");
                cev.initCustomEvent(
                  "ofc-vidplay-response",
                  false,
                  false,
                  JSON.stringify({ id: reqId, status: status, ok: ok, body: bodyText || "" })
                );
                doc.dispatchEvent(cev);
              } catch (e2) {}
            };
            try {
              let payload = JSON.parse(String((ev && ev.detail) || "{}"));
              reqId = String(payload.id || "");
              let maxW = parseInt(payload.max_width, 10);
              if (!isFinite(maxW) || maxW < 160 || maxW > 1280) {
                maxW = 640;
              }
              let target = "";
              let act = String(payload.action || "play").toLowerCase();
              if (act !== "play" && act !== "prepare" && act !== "status") {
                act = "play";
              }
              if (act === "status") {
                target = "http://127.0.0.1:4255/status";
              } else if (typeof payload.v === "string" && /^[A-Za-z0-9_-]{11}$/.test(payload.v)) {
                target = "http://127.0.0.1:4255/" + act + "?v=" + encodeURIComponent(payload.v) + "&max_width=" + maxW;
              } else if (typeof payload.url === "string" && /^https?:\/\//i.test(payload.url)) {
                target = "http://127.0.0.1:4255/" + act + "?url=" + encodeURIComponent(payload.url) + "&max_width=" + maxW;
              } else {
                reply(400, false, '{"error":"invalid_target"}');
                return;
              }
              // OFC-Net v2.28.0: in e10s content process, always dispatch OFCVidPlay:Open
              // directly to parent process (avoids onreadystatechange status=0 race & leaks).
              if (Services.appinfo.processType === Ci.nsIXULRuntime.PROCESS_TYPE_CONTENT && Services.cpmm) {
                let ipcDone = false;
                let ipcTimer = null;
                let onReply = function (msg) {
                  let d = (msg && msg.data) || {};
                  if (String(d.id || "") !== reqId) return;
                  ipcDone = true;
                  if (ipcTimer) { try { ipcTimer.cancel(); } catch (et) {} ipcTimer = null; }
                  try { Services.cpmm.removeMessageListener("OFCVidPlay:Reply", onReply); } catch (er) {}
                  reply(d.status || 0, !!d.ok, String(d.body || ""));
                };
                try {
                  ipcTimer = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
                  ipcTimer.initWithCallback({
                    notify: function () {
                      if (ipcDone) return;
                      ipcDone = true;
                      try { Services.cpmm.removeMessageListener("OFCVidPlay:Reply", onReply); } catch (er) {}
                      reply(504, false, '{"error":"bridge_ipc_timeout"}');
                    }
                  }, 41000, Ci.nsITimer.TYPE_ONE_SHOT);
                  Services.cpmm.addMessageListener("OFCVidPlay:Reply", onReply);
                  Services.cpmm.sendAsyncMessage("OFCVidPlay:Open", { id: reqId, target: target });
                  return;
                } catch (ec) {
                  if (ipcTimer) { try { ipcTimer.cancel(); } catch (et2) {} }
                  try { Services.cpmm.removeMessageListener("OFCVidPlay:Reply", onReply); } catch (er2) {}
                }
              }
              let xhr = Cc["@mozilla.org/xmlextras/xmlhttprequest;1"].createInstance(Ci.nsIXMLHttpRequest);
              xhr.open("GET", target, true);
              xhr.timeout = 40000;
              xhr.onreadystatechange = function () {
                if (xhr.readyState === 4) {
                  reply(xhr.status || 0, xhr.status === 200, String(xhr.responseText || ""));
                }
              };
              xhr.ontimeout = function () {
                reply(504, false, '{"error":"bridge_timeout"}');
              };
              xhr.onerror = function () {
                reply(0, false, '{"error":"bridge_unreachable"}');
              };
              xhr.send(null);
            } catch (e1) {
              reply(500, false, '{"error":"relay_exception"}');
            }
          }, false, true);
        }
      } catch (e) {
        // ignore
      }
    }

    if (isHttps && matchesDomainList(docHost, ["youtube.com"])) {
      this._loadInternalScript("youtube-video-first.user.js", contentWin);
    }

    if (isTopWindow && docURI && (isHttps || docURI.schemeIs("http"))) {
      this._loadInternalScript("video-offload.user.js", contentWin);
    }
  },
};

var NSGetFactory = XPCOMUtils.generateNSGetFactory([
  InternalUserscriptsService,
]);
