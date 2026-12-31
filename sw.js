/* 한 번 열면 저장해 두고, 인터넷이 없을 때도 저장본을 보여 준다.
   새 버전이 나오면 바뀐 파일만 받는다 (주소 뒤 ?v= 값이 같으면 전에 받아 둔 것을 그대로 쓴다) */
const V="note-ac159c39", F=["index.html", "manifest.webmanifest", "drugs.json?v=868586fe", "offlabel.json?v=f69593cf", "note-400.woff2?v=7acdc320", "note-500.woff2?v=a983de33", "note-700.woff2?v=f4a39123", "note-logo.woff2?v=d73d8313", "icon-180.png?v=685b1372", "icon-192.png?v=fd5ab395", "icon-512.png?v=7463d6ac", "icon-tab.png?v=7e04ce19", "icon-tab.svg?v=43d7d590"];
let C;const cache=()=>C||=caches.open(V);
self.addEventListener("install",e=>e.waitUntil((async()=>{
  const c=await caches.open(V);
  await Promise.all(F.map(async u=>{
    const had=u.includes("?v=")&&await caches.match(u);
    if(had)return c.put(u,had);
    const r=await fetch(new Request(u.includes("?v=")?u:u+"?v="+V,{cache:"reload"}));
    if(!r.ok)throw new Error(u+" "+r.status);
    return c.put(u,r);
  }));
  await self.skipWaiting();
})()));
self.addEventListener("activate",e=>e.waitUntil((async()=>{
  for(const k of await caches.keys())if(k!==V&&(k.startsWith("note-")||k==="font"))await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener("fetch",e=>{
  const r=e.request;if(r.method!=="GET"||new URL(r.url).origin!==location.origin)return;
  e.respondWith((async()=>{
    const c=await cache();
    return (r.mode==="navigate"?await c.match("index.html"):await c.match(r)||await c.match(r,{ignoreSearch:true}))||fetch(r);
  })());
});
