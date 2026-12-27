// network first so updates arrive, cached copy when offline
const CACHE="restos-v11";
const FILES=["./","manifest.json","icon.png","leaflet.js","leaflet.css","fonts/barlow-latin-400-normal.woff2","fonts/barlow-latin-600-normal.woff2","fonts/barlow-latin-ext-400-normal.woff2","fonts/barlow-latin-ext-600-normal.woff2","fonts/barlow-semi-condensed-latin-700-normal.woff2"];
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES.map(f=>new Request(f,{cache:"reload"})))))});
// old versions are deleted, or the oldest one would answer when offline
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(n=>n.startsWith("restos-")&&n!==CACHE).map(n=>caches.delete(n)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
  if(e.request.method!=="GET"||new URL(e.request.url).origin!==location.origin)return;
  e.respondWith(fetch(e.request,{cache:"no-cache"}).then(r=>{if(r.ok){const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy))}return r}).catch(()=>caches.match(e.request,{ignoreSearch:true})));
});
