/* Goldbox offline support. The app itself is cached so it opens without signal; your numbers are kept offline by the page and Firebase, never here. */
const VERSION = "goldbox-v138";
const SHELL = `${VERSION}-shell`;
const ASSETS = "goldbox-parts-1"; /* stays from version to version, so an update downloads only the app. Count it up when a file in pdf/ changes */
const CORE = ["./", "./index.html", "./manifest.webmanifest", "./market.json", "./icon-32.png", "./icon-180.png", "./icon-192.png", "./icon-512.png"];
const FB = "https://www.gstatic.com/firebasejs/10.12.2/"; /* same version as FB_VER in index.html */
const FONTS = "https://fonts.googleapis.com/css2?family=Barlow:wght@500;600;700;800&family=Barlow+Condensed:wght@600;700&display=swap"; /* same address as in index.html */
const PARTS = ["firebase-app-compat.js", "firebase-auth-compat.js", "firebase-firestore-compat.js"].map(f => FB + f).concat(["pdf/pdf.min.js", "pdf/pdf.worker.min.js"].map(f => new URL(f, self.registration.scope).href));
const WAIT = 3000; /* with a weak signal, how long the page may take before the copy on the device opens instead */
const ANY = { ignoreVary: true };
/* without the page itself the new version isn't taken, and the one before it stays and keeps working */
self.addEventListener("install", e => {
  e.waitUntil(caches.open(SHELL).then(c => Promise.all(CORE.map(u => c.add(new Request(u, { cache: "no-cache" })).catch(err => { if (u === "./" || u === "./index.html") throw err; })))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith("goldbox-") && k !== SHELL && k !== ASSETS).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
/* everything else the app needs without internet: sign-in and sync, the payslip reader, the letters. The page asks for it at every start; only what is missing is downloaded. true = all of it is here */
async function keep(c, u) {
  const hit = await c.match(u, ANY); if (hit) return hit;
  let r; try { r = await fetch(u); } catch (e) { if (u.startsWith(self.location.origin)) throw e; r = await fetch(u, { mode: "no-cors" }); }
  if (!r.ok && r.type !== "opaque") throw new Error(u);
  await c.put(u, r.clone()); return r;
}
let filling = null;
function fill() {
  return filling || (filling = (async () => {
    const c = await caches.open(ASSETS), all = PARTS.map(u => keep(c, u));
    all.push(keep(c, FONTS).then(r => r.clone().text()).then(t => Promise.all((t.match(/https:\/\/fonts\.gstatic\.com\/[^)"']+/g) || []).map(u => keep(c, u)))));
    return (await Promise.allSettled(all)).every(x => x.status === "fulfilled");
  })().catch(() => false).finally(() => { filling = null; }));
}
self.addEventListener("message", e => { if (e.data === "fill") e.waitUntil(fill().then(ok => { if (e.ports[0]) e.ports[0].postMessage(ok); })); });
/* the newest from the internet; the copy on the device without signal, when the answer is an error or a Wi-Fi sign-in page, or when it takes longer than WAIT */
async function networkFirst(e) {
  const req = e.request, c = await caches.open(SHELL), page = req.mode === "navigate";
  const copy = async () => (await c.match(req, { ignoreSearch: true, ignoreVary: true })) || (page ? c.match("./index.html") : undefined);
  const net = (page ? fetch(req.url, { cache: "no-cache", credentials: "same-origin" }) : fetch(req, { cache: "no-cache" })).then(async res => {
    if (!res.ok || res.redirected) return (await copy()) || res;
    await c.put(page ? "./index.html" : req, res.clone()); return res;
  }).catch(async () => (await copy()) || Response.error());
  e.waitUntil(net);
  let t; const slow = new Promise(r => { t = setTimeout(() => copy().then(r), WAIT); });
  const first = await Promise.race([net, slow]); clearTimeout(t);
  return first || net;
}
async function cacheFirst(req) {
  const c = await caches.open(ASSETS), hit = await c.match(req, ANY); if (hit) return hit;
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
  if (url.origin === self.location.origin) e.respondWith(url.pathname.startsWith("/pdf/") ? cacheFirst(e.request) : networkFirst(e));
  else if (["fonts.googleapis.com", "fonts.gstatic.com"].includes(url.hostname) || (url.hostname === "www.gstatic.com" && url.pathname.startsWith("/firebasejs/"))) e.respondWith(cacheFirst(e.request));
});
