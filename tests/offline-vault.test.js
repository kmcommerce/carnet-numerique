const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const {webcrypto} = require("node:crypto");

test("vault encrypts records, isolates scopes, and locks without deleting ciphertext", async () => {
  const storage = () => {const m=new Map();return {getItem:k=>m.get(k)||null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k)};};
  const sessionStorage=storage(), localStorage=storage();
  const document={cookie:"carnet_scope=scopeA",documentElement:{dataset:{}}};
  const window={crypto:webcrypto,indexedDB:{},addEventListener:()=>{}};
  const context={window,document,sessionStorage,localStorage,crypto:webcrypto,TextEncoder,TextDecoder,
    Uint8Array,atob,navigator:{onLine:false},location:{pathname:"/offline/"}};
  const data={scope:"scopeA",key:Buffer.alloc(32,1).toString("base64"),expires:Date.now()+60000,issued:Date.now()};
  sessionStorage.setItem("carnet-vault-lease-v1",JSON.stringify(data));
  vm.runInNewContext(fs.readFileSync("static/js/vault.js","utf8"),context);
  const vault=window.CarnetVault;
  const record={id:123,snapshot:{name:"Synthetic Name"}};
  const encrypted=await vault.seal(record,"id");
  assert(!JSON.stringify(encrypted).includes("Synthetic Name"));
  assert.equal((await vault.unseal(encrypted,"id")).snapshot.name,"Synthetic Name");
  document.cookie="carnet_scope=scopeB";
  await assert.rejects(vault.unseal(encrypted,"id"));
  document.cookie="carnet_scope=scopeA";
  sessionStorage.setItem("carnet-vault-lease-v1",JSON.stringify(data));
  vault.lock();
  await assert.rejects(vault.unseal(encrypted,"id"));
  assert(encrypted.cipher.length>0);
});

test("no scope or denied lease never produces a background retry storm", async () => {
  const storage = () => { const m = new Map(); return {getItem:k=>m.get(k)||null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k)}; };
  const sessionStorage=storage(), localStorage=storage(), document={cookie:""};
  const window={crypto:webcrypto,indexedDB:{},addEventListener:()=>{}};
  let requests=0;
  const context={window,document,sessionStorage,localStorage,crypto:webcrypto,TextEncoder,TextDecoder,
    Uint8Array,atob,navigator:{onLine:true},location:{pathname:"/offline/"},
    fetch:async()=>{requests++;return {ok:false,status:403};}};
  vm.runInNewContext(fs.readFileSync("static/js/vault.js","utf8"),context);
  const vault=window.CarnetVault;
  await assert.rejects(vault.ready());
  assert.equal(requests,0);
  document.cookie="carnet_scope=scopeA";
  await assert.rejects(vault.ready());
  await assert.rejects(vault.ready());
  assert.equal(requests,1);
  assert.equal(vault.available(),false);
});
