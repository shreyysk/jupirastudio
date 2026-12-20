/* Cookie-free stats: remembers where this visit came from (for the booking form)
   and sends tiny "a video was played" beacons. Nothing is sent if the browser asks not to be tracked. */
(function () {
  "use strict";
  var off = navigator.doNotTrack === "1" || window.doNotTrack === "1" || navigator.globalPrivacyControl === true;
  try {
    if (!sessionStorage.getItem("jsrc")) {
      var q = new URLSearchParams(location.search), src = q.get("utm_source") || q.get("ref") || "";
      if (!src && document.referrer) {
        try { var h = new URL(document.referrer).hostname.replace(/^www\./, ""); if (h !== location.hostname.replace(/^www\./, "")) src = h; } catch (e) {}
      }
      sessionStorage.setItem("jsrc", (src || "direct").slice(0, 100));
      sessionStorage.setItem("jland", location.pathname.slice(0, 200));
    }
  } catch (e) {}
  // On the static copy of the site (Netlify) stats go to the Flask server named in <meta name="jupira-api">.
  var apiMeta = document.querySelector('meta[name="jupira-api"]');
  var api = apiMeta ? apiMeta.content : null;
  var sent = {};
  function beacon(data) {
    if (off || !navigator.sendBeacon || api === "") return;
    try { navigator.sendBeacon((api || "") + "/e", new Blob([JSON.stringify(data)], { type: "text/plain" })); } catch (e) {}
  }
  window.jtrack = function (kind, label) {
    if (!label) return;
    var k = kind + "|" + label;
    if (sent[k]) return;  // once per page view is enough
    sent[k] = 1;
    beacon({ k: kind, l: label });
  };
  if (api) {  // static pages have no server to count the visit, so report it
    var q2 = new URLSearchParams(location.search), rh = "";
    try { if (document.referrer) { rh = new URL(document.referrer).hostname; if (rh === location.hostname) rh = ""; } } catch (e) {}
    beacon({ k: "pv", l: location.pathname, r: rh, u: q2.get("utm_source") || q2.get("ref") || "" });
  }
  window.jsource = function () {
    try { return { source: sessionStorage.getItem("jsrc") || "", landing: sessionStorage.getItem("jland") || "" }; }
    catch (e) { return { source: "", landing: "" }; }
  };
})();
