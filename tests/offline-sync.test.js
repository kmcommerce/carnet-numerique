const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync("static/js/offline-sync.js", "utf8");

function harness(reply, count = 1) {
  const items = Array.from({length: count}, (_, i) => ({
    client_uuid: String(i), type: "visit", payload: {}
  }));
  const removed = [], updated = [], requests = [];
  const chip = {};
  const win = {
    AbortController,
    CarnetOutbox: {
      isAvailable: () => true,
      listPending: async () => items,
      countByStatus: async () => ({pending: items.length - removed.length, error: updated.length}),
      remove: async id => { removed.push(id); },
      update: async (id, patch) => { updated.push({id, patch}); },
    },
  };
  const ctx = {
    window: win, navigator: {onLine: true}, document: {
      readyState: "loading", addEventListener() {}, getElementById: () => chip,
      querySelector: () => null, cookie: "",
    },
    AbortController, setTimeout, clearTimeout, fetch: async (url, opts) => {
      if (url === "/healthz/") return {ok: true};
      const batch = JSON.parse(opts.body).items;
      requests.push(batch);
      return reply(batch);
    },
  };
  vm.runInNewContext(source, ctx);
  return {sync: win.CarnetSync, removed, updated, requests, chip};
}

test("concurrent drains submit only one batch", async () => {
  const h = harness(batch => ({ok: true, json: async () => ({
    results: batch.map(item => ({...item, status: "created", id: 1}))
  })}));
  await Promise.all([h.sync.drain(), h.sync.drain()]);
  assert.equal(h.requests.length, 1);
  assert.deepEqual(h.removed, ["0"]);
});

test("invalid response cannot remove items", async () => {
  const h = harness(() => ({ok: true, json: async () => ({
    results: [{client_uuid: "wrong", type: "visit", status: "created", id: 1}]
  })}));
  await h.sync.drain();
  assert.equal(h.removed.length, 0);
  assert.equal(h.updated.length, 0);
});

test("auth failure stops later batches and preserves queued items", async () => {
  const h = harness(() => ({ok: false, status: 403}), 26);
  await h.sync.drain();
  assert.equal(h.requests.length, 1);
  assert.equal(h.removed.length, 0);
  assert.match(h.chip.textContent, /Sign in to sync/);
});
