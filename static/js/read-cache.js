(function (global) {
  "use strict";
  var DB_NAME = "carnet-outbox";
  var DB_VERSION = 2;
  var PATIENTS = "patients";
  var META = "meta";
  var RECENT_KEY = "recent-patients";

  function openDb() {
    return new Promise(function (resolve, reject) {
      if (!("indexedDB" in global)) { reject(new Error("IndexedDB unavailable")); return; }
      var req = global.indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = function () {
        var db = req.result;
        if (!db.objectStoreNames.contains("outbox")) {
          var store = db.createObjectStore("outbox", { keyPath: "client_uuid" });
          store.createIndex("created_at", "created_at", { unique: false });
          store.createIndex("status", "status", { unique: false });
        }
        if (!db.objectStoreNames.contains(PATIENTS)) {
          db.createObjectStore(PATIENTS, { keyPath: "id" });
        }
        if (!db.objectStoreNames.contains(META)) {
          db.createObjectStore(META, { keyPath: "key" });
        }
      };
      req.onsuccess = function () { resolve(req.result); };
      req.onerror = function () { reject(req.error || new Error("open failed")); };
    });
  }

  function run(storeName, mode, fn) {
    return openDb().then(function (db) {
      return new Promise(function (resolve, reject) {
        var tx = db.transaction(storeName, mode);
        var store = tx.objectStore(storeName);
        var result;
        var value;
        tx.oncomplete = function () { db.close(); resolve(value); };
        tx.onerror = function () { db.close(); reject(tx.error); };
        tx.onabort = function () { db.close(); reject(tx.error || new Error("aborted")); };
        try { result = fn(store); } catch (e) { tx.abort(); reject(e); return; }
        if (result && typeof result.onsuccess !== "undefined") {
          result.onsuccess = function () { value = result.result; };
        } else {
          value = result;
        }
      });
    });
  }

  function savePatient(id, snapshot) {
    var rec = { id: Number(id), snapshot: snapshot, updated_at: new Date().toISOString() };
    return run(PATIENTS, "readwrite", function (s) { return s.put(rec); }).then(function () { return rec; });
  }

  function getPatient(id) {
    return run(PATIENTS, "readonly", function (s) { return s.get(Number(id)); });
  }

  function listPatients() {
    return run(PATIENTS, "readonly", function (s) { return s.getAll(); }).then(function (rows) {
      return (rows || []).sort(function (a, b) {
        return (b.updated_at || "").localeCompare(a.updated_at || "");
      });
    });
  }

  function saveRecentList(list) {
    var rec = { key: RECENT_KEY, value: list, updated_at: new Date().toISOString() };
    return run(META, "readwrite", function (s) { return s.put(rec); }).then(function () { return rec; });
  }

  function getRecentList() {
    return run(META, "readonly", function (s) { return s.get(RECENT_KEY); })
      .then(function (rec) { return rec ? rec.value : []; });
  }

  function removePatient(id) {
    return run(PATIENTS, "readwrite", function (s) { return s.delete(Number(id)); });
  }

  function clear() {
    return Promise.all([
      run(PATIENTS, "readwrite", function (s) { return s.clear(); }),
      run(META, "readwrite", function (s) { return s.clear(); })
    ]).then(function () {});
  }

  function capturePatientSnapshot(id) {
    return fetch("/api/v1/patients/" + id + "/snapshot/", {
      credentials: "same-origin",
      headers: { "Accept": "application/json" }
    }).then(function (res) {
      if (!res.ok) throw new Error("snapshot " + res.status);
      return res.json();
    }).then(function (data) { return savePatient(id, data); });
  }

  function captureRecentPatients() {
    return fetch("/api/v1/patients/?page=1", {
      credentials: "same-origin",
      headers: { "Accept": "application/json" }
    }).then(function (res) {
      if (!res.ok) throw new Error("patients " + res.status);
      return res.json();
    }).then(function (data) {
      var rows = (data && data.results) || [];
      var list = rows.map(function (p) {
        return {
          id: p.id, patient_code: p.patient_code,
          first_name: p.first_name, last_name: p.last_name,
          phone_display: p.phone_display, consent_status: p.consent_status
        };
      });
      return saveRecentList(list);
    });
  }

  global.CarnetCache = {
    isAvailable: function () { return "indexedDB" in global; },
    savePatient: savePatient,
    getPatient: getPatient,
    listPatients: listPatients,
    saveRecentList: saveRecentList,
    getRecentList: getRecentList,
    removePatient: removePatient,
    clear: clear,
    capturePatientSnapshot: capturePatientSnapshot,
    captureRecentPatients: captureRecentPatients
  };
})(window);
