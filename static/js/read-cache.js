(function (global) {
  "use strict";
  const store=global.CarnetSecureStore;
  const vault=global.CarnetVault;
  const maxAge=4*3600*1000;
  function fresh(rec) { return rec && Date.now()-Date.parse(rec.updated_at)<maxAge; }
  function savePatient(id,snapshot,scope) { return store.put("patients","id",{id:Number(id),snapshot,updated_at:new Date().toISOString()},scope); }
  async function getPatient(id) { const rec=await store.get("patients","id",Number(id)); return fresh(rec)?rec:undefined; }
  async function listPatients() { return (await store.all("patients","id")).filter(fresh).sort((a,b)=>b.updated_at.localeCompare(a.updated_at)); }
  function saveRecentList(value,scope) { return store.put("meta","key",{key:"recent-patients",value,updated_at:new Date().toISOString()},scope); }
  async function getRecentList() { const rec=await store.get("meta","key","recent-patients"); return fresh(rec)?rec.value:[]; }
  function removePatient(id) { return store.remove("patients",Number(id)); }

  async function capturePatientSnapshot(id) {
    const v=await vault.ready();
    return fetch("/api/v1/patients/" + id + "/snapshot/", {
      credentials: "same-origin",
      headers: { "Accept": "application/json" }
    }).then(function (res) {
      if (!res.ok) throw new Error("snapshot " + res.status);
      return res.json();
    }).then(function (data) { return savePatient(id, data, v.scope); });
  }

  async function captureRecentPatients() {
    const v=await vault.ready();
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
      return saveRecentList(list, v.scope);
    });
  }

  global.CarnetCache = {
    isAvailable: function () { return vault.available(); },
    savePatient: savePatient,
    getPatient: getPatient,
    listPatients: listPatients,
    saveRecentList: saveRecentList,
    getRecentList: getRecentList,
    removePatient: removePatient,
    capturePatientSnapshot: capturePatientSnapshot,
    captureRecentPatients: captureRecentPatients
  };
})(window);
