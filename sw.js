/* Goldbox offline support. The app itself is cached so it opens without signal; your numbers are kept offline by the page and Firebase, never here. */
const VERSION = "goldbox-v111";
const SHELL = `${VERSION}-shell`, ASSETS = `${VERSION}-assets`;
const CORE = ["./", "./index.html", "./manifest.webmanifest", "./market.json", "./icon-32.png", "./icon-180.png", "./icon-192.png", "./icon-512.png"];
const FB = "https://www.gstatic.com/firebasejs/10.12.2/"; /* same version as FB_VER in index.html */
const LIBS = ["firebase-app-compat.js", "firebase-auth-compat.js", "firebase-firestore-compat.js"].map(f => FB + f);
self.addEventListener("install", e => {
  e.waitUntil(Promise.all([
    caches.open(SHELL).then(c => Promise.all(CORE.map(u => c.add(u).catch(() => {})))),
    caches.open(ASSETS).then(c => Promise.all(LIBS.map(u => fetch(u, { mode: "no-cors" }).then(r => c.put(u, r)).catch(() => {}))))
  ]).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith("goldbox-") && !k.startsWith(VERSION + "-")).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
async function networkFirst(req) {
  const c = await caches.open(SHELL), page = req.mode === "navigate";
  try {
    const res = await (page ? fetch(req.url, { cache: "no-cache", credentials: "same-origin" }) : fetch(req, { cache: "no-cache" }));
    if (res && res.ok) c.put(page ? "./index.html" : req, res.clone());
    return res;
  } catch (e) { return (await c.match(req, { ignoreSearch: true })) || (page && await c.match("./index.html")) || Response.error(); }
}
async function cacheFirst(req) {
  const c = await caches.open(ASSETS), hit = await c.match(req); if (hit) return hit;
  try { const res = await fetch(req); if (res && (res.ok || res.type === "opaque")) await c.put(req, res.clone()); return res; } catch (e) { return Response.error(); }
}
/* a message from the phone's Share menu: it waits on the device until the page has read it, and never goes to a server */
async function shared(req) {
  try { const f = await req.formData(), c = await caches.open("shared"); await c.put("./shared", new Response(["title", "text", "url"].map(k => f.get(k) || "").join("\n").slice(0, 20000))); } catch (e) {}
  return Response.redirect("./#shared", 303);
}
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method === "POST" && url.origin === self.location.origin && url.pathname.endsWith("/share")) return e.respondWith(shared(e.request));
  if (e.request.method !== "GET") return;
  if (url.origin === self.location.origin) e.respondWith(url.pathname.startsWith("/pdf/") ? cacheFirst(e.request) : networkFirst(e.request));
  else if (["fonts.googleapis.com", "fonts.gstatic.com"].includes(url.hostname) || (url.hostname === "www.gstatic.com" && url.pathname.startsWith("/firebasejs/"))) e.respondWith(cacheFirst(e.request));
});
