"use strict";
const NGEP_OFFLINE=(()=>{
  const supported=()=>window.isSecureContext&&!!window.crypto?.subtle&&!!window.indexedDB;
  const utf8=new TextEncoder(),decoder=new TextDecoder();
  const hex=bytes=>Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
  const requestId=()=>hex(crypto.getRandomValues(new Uint8Array(16)));
  const scopeValid=s=>typeof s==="string"&&/^[a-f0-9]{64}$/.test(s);
  const idValid=s=>typeof s==="string"&&/^[a-f0-9]{32}$/.test(s);
  function db(){
    return new Promise((resolve,reject)=>{
      const request=indexedDB.open("ngep-device-outbox",1);
      request.onupgradeneeded=()=>{const store=request.result.createObjectStore("encrypted",{keyPath:"id"});store.createIndex("scope","scope")};
      request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(new Error("Device storage unavailable"));
      request.onblocked=()=>reject(new Error("Close other NGEP tabs and retry"));
    });
  }
  async function transaction(mode,operation){
    const connection=await db();
    try{return await new Promise((resolve,reject)=>{
      const tx=connection.transaction("encrypted",mode),store=tx.objectStore("encrypted");let result;
      try{operation(store,v=>result=v,tx)}catch(e){tx.abort();reject(e);return}
      tx.oncomplete=()=>resolve(result);tx.onabort=tx.onerror=()=>reject(new Error("Device storage operation failed"));
    })}finally{connection.close()}
  }
  async function key(pass,salt){
    if(typeof pass!=="string"||pass.length<12||pass.length>256)throw Error("Use a separate offline passphrase of 12–256 characters");
    const material=await crypto.subtle.importKey("raw",utf8.encode(pass),"PBKDF2",false,["deriveKey"]);
    return crypto.subtle.deriveKey({name:"PBKDF2",hash:"SHA-256",salt,iterations:310000},material,{name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
  }
  async function list(scope){
    if(!supported()||!scopeValid(scope))throw Error("Encrypted offline storage is unavailable");
    return transaction("readonly",(store,done)=>{const r=store.index("scope").getAll(IDBKeyRange.only(scope),101);r.onsuccess=()=>done(r.result.map(x=>({id:x.id,created:x.created})).sort((a,b)=>a.created.localeCompare(b.created)))});
  }
  async function save(scope,payload,pass){
    if(!supported()||!scopeValid(scope)||!idValid(payload.request_id))throw Error("Encrypted offline storage is unavailable");
    const text=utf8.encode(JSON.stringify(payload));if(text.length>131072)throw Error("Offline submission exceeds 128 KiB");
    const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),id=payload.request_id;
    const ciphertext=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:utf8.encode(scope+":"+id)},await key(pass,salt),text);
    const row={id,scope,created:new Date().toISOString(),salt,iv,ciphertext};
    await transaction("readwrite",(store,done,tx)=>{const count=store.index("scope").count(IDBKeyRange.only(scope));count.onsuccess=()=>{if(count.result>=100){tx.abort();return}const r=store.add(row);r.onsuccess=()=>done(id)}});
    return id;
  }
  async function read(scope,id,pass){
    if(!supported()||!scopeValid(scope)||!idValid(id))throw Error("Invalid offline entry");
    const row=await transaction("readonly",(store,done)=>{const r=store.get(id);r.onsuccess=()=>done(r.result)});
    if(!row||row.scope!==scope)throw Error("Entry not available for this account");
    try{
      const plaintext=await crypto.subtle.decrypt({name:"AES-GCM",iv:row.iv,additionalData:utf8.encode(scope+":"+id)},await key(pass,row.salt),row.ciphertext);
      const payload=JSON.parse(decoder.decode(plaintext));if(payload.request_id!==id||payload.offline_scope!==scope||!/^[a-f0-9]{24}$/.test(payload.app_id))throw Error();
      return payload;
    }catch(e){throw Error("Cannot decrypt entry: check your offline passphrase")}
  }
  async function remove(scope,id){
    if(!supported()||!scopeValid(scope)||!idValid(id))throw Error("Invalid offline entry");
    return transaction("readwrite",(store,done)=>{const r=store.get(id);r.onsuccess=()=>{if(r.result?.scope===scope){const d=store.delete(id);d.onsuccess=()=>done(true)}else done(false)}});
  }
  return {supported,requestId,list,save,read,remove};
})();
if(window.isSecureContext&&"serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});
