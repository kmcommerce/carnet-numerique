(function (global) {
  "use strict";

  var DB_NAME = "carnet-outbox";
  var DB_VERSION = 2;
  var STORE = "outbox";

  function openDb() {
    return new Promise(function (resolve, reject) {
      if (!("indexedDB" in global)) { reject(new Error("IndexedDB unavailable")); return; }
      var req = global.indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = function () {
        var db = req.result;
        if (!db.objectStoreNames.contains(STORE)) {
          var store = db.createObjectStore(STORE, { keyPath: "client_uuid" });
          store.createIndex("created_at", "created_at", { unique: false });
          store.createIndex("status", "status", { unique: false });
        }
        if (!db.objectStoreNames.contains("patients")) {
          db.createObjectStore("patients", { keyPath: "id" });
        }
        if (!db.objectStoreNames.contains("meta")) {
          db.createObjectStore("meta", { keyPath: "key" });
        }
      };
      req.onsuccess = function () { resolve(req.result); };
      req.onerror = function () { reject(req.error || new Error("open failed")); };
    });
  }

  function run(mode, fn) {
    return openDb().then(function (db) {
      return new Promise(function (resolve, reject) {
        var tx = db.transaction(STORE, mode);
        var store = tx.objectStore(STORE);
        var result;
        try { result = fn(store); } catch (e) { reject(e); return; }
        if (result && typeof result.onsuccess !== "undefined") {
          result.onsuccess = function () { resolve(result.result); };
          result.onerror = function () { reject(result.error); };
        } else {
          tx.oncomplete = function () { resolve(result); };
          tx.onerror = function () { reject(tx.error); };
          tx.onabort = function () { reject(tx.error || new Error("aborted")); };
        }
      });
    });
  }

  function uuid() {
    if (global.crypto && global.crypto.randomUUID) return global.crypto.randomUUID();
    var b = new Uint8Array(16);
    global.crypto.getRandomValues(b);
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    var hex = [];
    for (var i = 0; i < 16; i++) hex.push((b[i] + 0x100).toString(16).slice(1));
    return hex.slice(0, 4).join("") + "-" + hex.slice(4, 6).join("") + "-" +
           hex.slice(6, 8).join("") + "-" + hex.slice(8, 10).join("") + "-" +
           hex.slice(10, 16).join("");
  }

  function byCreated(a, b) { return (a.created_at || "").localeCompare(b.created_at || ""); }

  function listByStatus(status) {
    return openDb().then(function (db) {
      return new Promise(function (resolve, reject) {
        var tx = db.transaction(STORE, "readonly");
        var idx = tx.objectStore(STORE).index("status");
        var req = idx.getAll(status);
        req.onsuccess = function () { resolve(req.result.sort(byCreated)); };
        req.onerror = function () { reject(req.error); };
      });
    });
  }

  function countByStatus() {
    return Promise.all([listByStatus("pending"), listByStatus("error")])
      .then(function (r) { return { pending: r[0].length, error: r[1].length }; });
  }

  global.CarnetOutbox = {
    isAvailable: function () { return "indexedDB" in global; },
    uuid: uuid,
    enqueue: function (type, payload) {
      var item = {
        client_uuid: uuid(), type: type, payload: payload,
        created_at: new Date().toISOString(),
        status: "pending", attempts: 0, last_error: null, server_id: null
      };
      return run("readwrite", function (s) { return s.put(item); })
        .then(function () { return item; });
    },
    get: function (client_uuid) {
      return run("readonly", function (s) { return s.get(client_uuid); });
    },
    listPending: function () { return listByStatus("pending"); },
    listFailed: function () { return listByStatus("error"); },
    countByStatus: countByStatus,
    update: function (client_uuid, patch) {
      return run("readonly", function (s) { return s.get(client_uuid); }).then(function (it) {
        if (!it) return null;
        var merged = Object.assign({}, it, patch || {});
        return run("readwrite", function (s) { return s.put(merged); })
          .then(function () { return merged; });
      });
    },
    remove: function (client_uuid) {
      return run("readwrite", function (s) { return s.delete(client_uuid); });
    },
    clear: function () {
      return run("readwrite", function (s) { return s.clear(); });
    }
  };
})(window);
