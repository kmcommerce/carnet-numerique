(function (global) {
  "use strict";

  var SYNC_URL = "/api/v1/sync/";
  var HEALTH_URL = "/healthz/";
  var POLL_MS = 15000;
  var PING_TIMEOUT_MS = 3000;
  var BATCH_SIZE = 25;
  var syncing = false;
  var pingTimer = null;
  var authBlocked = false;

  function getCookie(name) {
    var m = document.cookie.match(new RegExp("(^|; )" + name + "=([^;]*)"));
    return m ? decodeURIComponent(m[2]) : "";
  }

  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) return meta.content;
    return getCookie("csrftoken");
  }

  function ping() {
    return new Promise(function (resolve) {
      if (!("fetch" in global)) { resolve(navigator.onLine); return; }
      var ctrl = ("AbortController" in global) ? new AbortController() : null;
      var timer = setTimeout(function () { if (ctrl) ctrl.abort(); resolve(false); }, PING_TIMEOUT_MS);
      var opts = { method: "GET", cache: "no-store", credentials: "same-origin" };
      if (ctrl) opts.signal = ctrl.signal;
      fetch(HEALTH_URL, opts).then(function (res) {
        clearTimeout(timer); resolve(res.ok);
      }).catch(function () {
        clearTimeout(timer); resolve(false);
      });
    });
  }

  function setChip(state, text) {
    var el = document.getElementById("offline-chip");
    if (!el) return;
    el.className = "offline-chip offline-chip--" + state;
    el.textContent = text || "";
    el.hidden = !text;
  }

  function refreshChip() {
    if (!global.CarnetOutbox || !global.CarnetOutbox.isAvailable()) {
      setChip("warn", ""); return Promise.resolve();
    }
    return global.CarnetOutbox.countByStatus().then(function (counts) {
      var pending = counts.pending || 0;
      var failed = counts.error || 0;
      return ping().then(function (online) {
        if (!online) {
          setChip("offline", pending > 0 ? ("Offline - " + pending + " queued") : "Offline");
          return;
        }
        if (pending > 0 && authBlocked) { setChip("warn", "Sign in to sync " + pending + " queued"); return; }
        if (pending > 0) { setChip("syncing", "Syncing " + pending + "..."); return; }
        if (failed > 0) { setChip("error", failed + " failed"); return; }
        setChip("ok", "");
      });
    }).catch(function () { setChip("warn", ""); });
  }

  function postBatch(items, scope) {
    var body = { items: items.map(function (it) {
      return { type: it.type, client_uuid: it.client_uuid, payload: it.payload };
    })};
    return fetch(SYNC_URL, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken(), ...(scope ? {"X-Carnet-Scope":scope} : {}) },
      body: JSON.stringify(body)
    });
  }

  function drain() {
    if (syncing) return Promise.resolve();
    if (!global.CarnetOutbox || !global.CarnetOutbox.isAvailable()) return Promise.resolve();
    syncing = true;
    return ping().then(function (online) {
      if (!online) return refreshChip();
      return global.CarnetOutbox.listPending().then(function (items) {
        if (!items.length) return;
        var scope = global.CarnetVault ? global.CarnetVault.current().scope : null;
        var cursor = 0;
        function step() {
          if (cursor >= items.length) return Promise.resolve();
          var chunk = items.slice(cursor, cursor + BATCH_SIZE);
          cursor += BATCH_SIZE;
          if (scope && global.CarnetVault.current().scope !== scope) throw new Error("Account changed");
          return postBatch(chunk, scope).then(function (res) {
            if (res.status === 401 || res.status === 403) {
              authBlocked = true;
              setChip("warn", "Sign in to sync " + items.length + " queued");
              throw new Error("Authentication required");
            }
            if (!res.ok) throw new Error("Sync request failed");
            authBlocked = false;
            return res.json().then(function (data) {
              var results = data.results;
              if (!Array.isArray(results) || results.length !== chunk.length) throw new Error("Incomplete sync reply");
              var expected = new Map(chunk.map(function (item) { return [item.client_uuid, item.type]; }));
              var seen = new Set();
              results.forEach(function (result) {
                if (!result || !expected.has(result.client_uuid) || expected.get(result.client_uuid) !== result.type ||
                    seen.has(result.client_uuid) || ["created", "replayed", "error"].indexOf(result.status) < 0 ||
                    (result.status !== "error" && !Number.isInteger(result.id))) throw new Error("Invalid sync reply");
                seen.add(result.client_uuid);
              });
              return results.reduce(function (p, r) {
                return p.then(function () {
                  if (r.status === "created" || r.status === "replayed") {
                    return global.CarnetOutbox.remove(r.client_uuid, scope);
                  }
                  return global.CarnetOutbox.update(r.client_uuid, {
                    status: "error", last_error: r.errors || { _: "unknown" }
                  }, scope);
                });
              }, Promise.resolve());
            });
          }).then(step);
        }
        return step();
      });
    }).then(function () { syncing = false; return refreshChip(); },
            function () { syncing = false; return refreshChip(); });
  }

  function boot() {
    if (pingTimer) clearInterval(pingTimer);
    global.addEventListener("online", function () { drain(); });
    global.addEventListener("offline", function () { refreshChip(); });
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible") { refreshChip(); drain(); }
    });
    pingTimer = setInterval(drain, POLL_MS);
    refreshChip();
    if (global.CarnetOutbox && global.CarnetOutbox.isAvailable()) {
      global.CarnetOutbox.listPending().then(function (items) {
        if (items.length) drain();
      }).catch(function () {});
    }
  }

  global.CarnetSync = { drain: drain, refreshChip: refreshChip, ping: ping, csrfToken: csrfToken };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})(window);
