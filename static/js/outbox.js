(function(global) {
  "use strict";
  const vault = global.CarnetVault;
  async function db(scope) {
    const v = await vault.ready();
    if (scope && v.scope !== scope) throw new Error("Account changed");
    return new Promise((resolve,reject) => {
      const req = indexedDB.open("carnet-secure-v1-" + v.scope, 1);
      req.onupgradeneeded=()=> {
        for (const [name,keyPath] of [["outbox","client_uuid"],["patients","id"],["meta","key"]])
          req.result.createObjectStore(name,{keyPath});
      };
      req.onsuccess=()=>resolve(req.result); req.onerror=()=>reject(req.error);
    });
  }
  async function run(store,mode,fn,scope) {
    const connection=await db(scope);
    return new Promise((resolve,reject)=>{
      const tx=connection.transaction(store,mode);
      let req;
      try { req=fn(tx.objectStore(store)); } catch(e) { tx.abort(); connection.close(); reject(e); return; }
      tx.oncomplete=()=>{connection.close();resolve(req.result);};
      tx.onabort=tx.onerror=()=>{connection.close();reject(tx.error || new Error("Storage failed"));};
    });
  }
  async function put(store,key,record,scope) {
    const v=await vault.ready();
    if(scope && v.scope!==scope) throw new Error("Account changed");
    const sealed=await vault.seal(record,key,v.scope);
    await run(store,"readwrite",s=>s.put(sealed),v.scope);
    return record;
  }
  async function get(store,key,id) {
    const v=await vault.ready(), rec=await run(store,"readonly",s=>s.get(id),v.scope);
    if (vault.current().scope!==v.scope) throw new Error("Account changed");
    return vault.unseal(rec,key);
  }
  async function all(store,key) {
    const v=await vault.ready(), rows=await run(store,"readonly",s=>s.getAll(),v.scope);
    if (vault.current().scope!==v.scope) throw new Error("Account changed");
    return Promise.all(rows.map(row=>vault.unseal(row,key)));
  }
  async function remove(store,id,scope) { return run(store,"readwrite",s=>s.delete(id),scope); }
  global.CarnetSecureStore={put,get,all,remove};
  async function list(status) { return (await all("outbox","client_uuid")).filter(x=>x.status===status).sort((a,b)=>a.created_at.localeCompare(b.created_at)); }
  global.CarnetOutbox={
    isAvailable:()=>vault.available(),
    uuid:()=>crypto.randomUUID(),
    enqueue:async(type,payload,id,scope)=>{
      const v=await vault.ready();
      if(scope && v.scope!==scope) throw new Error("Account changed");
      const uid=id||crypto.randomUUID(), previous=await get("outbox","client_uuid",uid);
      if(previous) {
        if(previous.type!==type || JSON.stringify(previous.payload)!==JSON.stringify(payload)) throw new Error("Queued submission changed");
        return previous;
      }
      return put("outbox","client_uuid",{client_uuid:uid,type,payload,created_at:new Date().toISOString(),
        status:"pending",attempts:0,last_error:null,server_id:null},v.scope);
    },
    get:id=>get("outbox","client_uuid",id),
    listPending:()=>list("pending"), listFailed:()=>list("error"),
    countByStatus:async()=>({pending:(await list("pending")).length,error:(await list("error")).length}),
    update:async(id,patch,scope)=> {
      if(scope && vault.current().scope!==scope) throw new Error("Account changed");
      const rec=await get("outbox","client_uuid",id);
      if(rec) return put("outbox","client_uuid",Object.assign(rec,patch),scope);
    },
    remove:(id,scope)=>remove("outbox",id,scope)
  };
})(window);
