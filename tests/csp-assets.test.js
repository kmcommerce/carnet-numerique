const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

function run(path, ctx) {
  vm.runInNewContext(fs.readFileSync(path, "utf8"), ctx);
}

function workerHarness({badPath, redirect, badAsset} = {}) {
  const handlers = {}, saved = new Map(), requested = [];
  let activated = false;
  const response = (text, mime, marker, redirected = false) => ({
    ok: true, redirected,
    headers: { get: name => name === "Content-Type" ? mime : marker },
    clone() { return this; }, async text() { return text; }
  });
  const shells = {
    "/offline/": '<link href="/static/css/offline-fallback.css?v=1"><script src="/static/js/offline-fallback.js?v=1"></script>',
    "/offline/patient/": '<link href="/static/css/offline-patient.css?v=1"><script src="/static/js/offline-reader.js"></script>'
  };
  run("templates/sw.js", {
    self: {
      addEventListener: (name, callback) => { handlers[name] = callback; },
      skipWaiting: async () => { activated = true; }
    },
    caches: { open: async () => ({put: async (key, value) => saved.set(key, value)}) },
    fetch: async (url, options) => {
      requested.push({url, options});
      if (url in shells) return response(shells[url], "text/html", url === badPath ? null : "generic", url === redirect);
      return response("", url === badAsset ? "text/html" : url.includes(".css") ? "text/css" : "text/javascript");
    }
  });
  return { saved, requested, activated: () => activated, install: () => {
    let promise;
    handlers.install({waitUntil: value => { promise = value; }});
    return promise;
  }};
}

test("both generic shells and all external dependencies precached before activation", async () => {
  const worker = workerHarness();
  await worker.install();
  assert.equal(worker.activated(), true);
  assert.equal(worker.saved.size, 6);
  assert.ok(worker.saved.has("/static/css/offline-fallback.css?v=1"));
  assert.ok(worker.saved.has("/static/js/offline-fallback.js?v=1"));
  assert.ok(worker.saved.has("/static/js/offline-reader.js"));
  assert.ok(worker.requested.every(r => r.options.credentials === "same-origin"));
});
test("unmarked shell, redirects and HTML substituted for assets cannot activate", async () => {
  for (const opts of [{badPath:"/offline/"},{redirect:"/offline/patient/"},{badAsset:"/static/js/offline-fallback.js?v=1"}]) {
    const worker = workerHarness(opts);
    await assert.rejects(worker.install());
    assert.equal(worker.activated(), false);
  }
});
test("external form controls preserve confirmation cancellation and region filter", () => {
  const handlers = {};
  let allowed = false, prevented = 0, submitted = 0;
  const form = {dataset:{confirm:"Confirmer l'enregistrement ?"}, addEventListener:(_,fn)=>handlers.submit=fn};
  const select = {form:{requestSubmit:()=>submitted++}, addEventListener:(_,fn)=>handlers.change=fn};
  run("static/js/form-actions.js", {
    document:{querySelectorAll: query => query.startsWith("form") ? [form] : [select]},
    window:{confirm: message => {assert.equal(message,form.dataset.confirm); return allowed;}}
  });
  handlers.submit({preventDefault:()=>prevented++});
  assert.equal(prevented,1);
  allowed=true;
  handlers.submit({preventDefault:()=>prevented++});
  assert.equal(prevented,1);
  handlers.change();
  assert.equal(submitted,1);
});
test("invitation fragment is imported and removed from address bar", () => {
  const label = {}, input = {value:""}, calls=[];
  run("static/js/staff-invitation.js",{
    document:{getElementById:id=>id==="invite-token"?input:label},
    location:{hash:"#synthetic-token",pathname:"/account/invitation/1/"},
    history:{replaceState:(...args)=>calls.push(args)}
  });
  assert.equal(input.value,"synthetic-token");
  assert.equal(label.hidden,true);
  assert.equal(calls[0][2],"/account/invitation/1/");
});
