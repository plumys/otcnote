/* 한 번 열면 저장해 두고, 인터넷이 없을 때 저장본을 보여 준다 */
const V="note-ebf368f7", F=["./","index.html","drugs.json","manifest.webmanifest","icon-180.png","icon-192.png","icon-512.png"];
self.addEventListener("install",e=>e.waitUntil(caches.open(V).then(c=>c.addAll(F.map(u=>new Request(u,{cache:"reload"})))).then(()=>self.skipWaiting())));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith("note-")&&x!==V).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
  const r=e.request,u=new URL(r.url);if(r.method!=="GET")return;
  if(u.hostname==="cdn.jsdelivr.net"){
    e.respondWith(caches.open("font").then(async c=>{const h=await c.match(r);if(h)return h;const n=await fetch(r);c.put(r,n.clone());return n}));return}
  if(u.origin!==location.origin)return;
  e.respondWith((async()=>{
    const c=await caches.open(V),h=await c.match(r,{ignoreSearch:true})||(r.mode==="navigate"?await c.match("index.html"):undefined);
    return h||fetch(r);
  })());
});
