/* App shell cache. The digest itself is cached by app.js in localStorage,
   so a stale service worker can never hide a newer digest. */
const CACHE = "tp-shell-v9";
const SHELL = [
  "./",
  // Versioned exactly as index.html asks for them: precaching the bare names
  // downloaded a second, unused copy of both files on every install.
  "./style.css?v=5",
  "./app.js?v=10",
  "./manifest.webmanifest",
  "./fonts/Vazirmatn-Regular.woff2",
  "./fonts/Vazirmatn-Medium.woff2",
  "./fonts/Vazirmatn-Bold.woff2",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/maskable-512.png",
  "./icons/apple-touch-icon.png",
  "./icons/close.svg",
  "./icons/copy.svg",
  "./icons/external.svg",
  "./icons/grid.svg",
  "./icons/pen.svg",
  "./icons/radar.svg",
  "./icons/refresh.svg",
  "./icons/sliders.svg",
  "./icons/spark.svg",
  "./icons/sun.svg",
  "./icons/feed_x.svg",
  "./icons/feed_linkedin.svg",
  "./icons/feed_instagram.svg",
  "./icons/feed_telegram.svg",
  "./icons/feed_youtube.svg",
  "./icons/feed_reddit.svg",
  "./icons/feed_hackernews.svg",
  "./icons/feed_github.svg",
  "./icons/feed_rss.svg",
  "./icons/feed_google_news.svg",
  "./icons/feed_google_trends.svg",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  // Live data always goes to the server; app.js decides how to fall back.
  if (url.pathname.includes("/api/")) return;

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put("./", copy));
          return response;
        })
        .catch(() => caches.match("./"))
    );
    return;
  }

  event.respondWith(
    // Network first: a fixed bug must reach the phone on the next load. The
    // cache is only the offline fallback, never the source of truth.
    fetch(request)
      .then((response) => {
        if (response && response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
        }
        return response;
      })
      .catch(() => caches.match(request))
  );
});
