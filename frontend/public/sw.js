/* Service Worker von VAMIREO.verein (App-Installation, 0.5.5).
 *
 * Datenschutz: Zwischengespeichert werden ausschließlich Programmdateien (/app/assets/, Symbole) und die
 * Offline-Seite – nie Antworten der API und damit nie personenbezogene Daten. Seiten werden immer zuerst vom Server
 * geladen; nur ohne Verbindung erscheint die Offline-Seite.
 */
const CACHE = "vamireo-verein-v1";
const OFFLINE = "/app/offline.html";
const PRECACHE = [OFFLINE, "/app/offline.css", "/app/icons/icon-192.png", "/app/icons/favicon-32.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((c) => c.addAll(PRECACHE))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return; // API nie anfassen und nie speichern

  if (req.mode === "navigate") {
    event.respondWith(fetch(req).catch(() => caches.match(OFFLINE)));
    return;
  }
  // Gehashte Programmdateien ändern sich nie: aus dem Speicher, sonst laden und ablegen.
  if (url.pathname.startsWith("/app/assets/") || url.pathname.startsWith("/app/icons/")) {
    event.respondWith(
      caches.match(req).then(
        (hit) =>
          hit ||
          fetch(req).then((res) => {
            if (res.ok) {
              const copy = res.clone();
              void caches.open(CACHE).then((c) => c.put(req, copy));
            }
            return res;
          }),
      ),
    );
  }
});
