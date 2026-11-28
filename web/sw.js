"use strict";
// Only public static assets, never authenticated API responses or credentials.
const CACHE="ngep-static-0200",ASSETS=["/","/studio.js","/designer-ui.js","/style.css","/offline.js","/manifest.webmanifest","/icon.svg"];
self.addEventListener("install",event=>event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(ASSETS))));
self.addEventListener("activate",event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("ngep-static-")&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",event=>{
  const r=event.request,url=new URL(r.url);
  if(r.method!=="GET"||url.origin!==self.location.origin||url.search||!ASSETS.includes(url.pathname))return;
  event.respondWith(fetch(r,{cache:"no-store"}).catch(async()=>{const cached=await caches.match(url.pathname,{cacheName:CACHE});return cached||Response.error()}));
});
