"use strict";
// Added in the next increment: encrypted local outbox. No API caching.
if(window.isSecureContext&&"serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});
