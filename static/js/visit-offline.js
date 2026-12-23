(function () {
  "use strict";
  var form = document.getElementById("visit-form");
  if (!form) return;
  var patientId = form.getAttribute("data-patient-id");
  if (!patientId) return;

  function collectPrescriptions() {
    var rows = [];
    var inputs = form.querySelectorAll('input[name^="prescriptions-"][name$="-drug_name"]');
    for (var i = 0; i < inputs.length; i++) {
      var drug = inputs[i].value.trim();
      if (!drug) continue;
      var prefix = inputs[i].name.replace(/-drug_name$/, "");
      var dosageEl = form.querySelector('input[name="' + prefix + '-dosage"]');
      var daysEl = form.querySelector('input[name="' + prefix + '-duration_days"]');
      var notesEl = form.querySelector('input[name="' + prefix + '-notes"]');
      var days = null;
      if (daysEl && daysEl.value) {
        var n = parseInt(daysEl.value, 10);
        if (n > 0) days = n;
      }
      rows.push({
        drug_name: drug,
        dosage: dosageEl ? dosageEl.value.trim() : "",
        duration_days: days,
        notes: notesEl ? notesEl.value.trim() : ""
      });
    }
    return rows;
  }

  function buildPayload() {
    var facilityEl = form.querySelector('select[name="facility"], input[name="facility"]');
    var dateEl = form.querySelector('input[name="visit_date"]');
    var notesEl = form.querySelector('[name="notes"]');
    var diagEl = form.querySelector('[name="diagnosis"]');
    var visitDate;
    try { visitDate = new Date(dateEl.value).toISOString(); }
    catch (e) { visitDate = new Date().toISOString(); }
    return {
      patient_id: parseInt(patientId, 10),
      facility_id: facilityEl ? parseInt(facilityEl.value, 10) : null,
      visit_date: visitDate,
      notes: notesEl ? notesEl.value : "",
      diagnosis: diagEl ? diagEl.value : "",
      prescriptions: collectPrescriptions()
    };
  }

  form.addEventListener("submit", function (ev) {
    if (!window.CarnetOutbox || !CarnetOutbox.isAvailable()) return;
    ev.preventDefault();
    var payload = buildPayload();
    if (!payload.facility_id) {
      window.alert("Please choose a facility first.");
      return;
    }
    var onlinePromise = navigator.onLine
      ? (window.CarnetSync ? CarnetSync.ping() : Promise.resolve(true))
      : Promise.resolve(false);
    onlinePromise.then(function (online) {
      if (online) { HTMLFormElement.prototype.submit.call(form); return; }
      return CarnetOutbox.enqueue("visit", payload).then(function () {
        if (window.CarnetSync) { CarnetSync.refreshChip(); CarnetSync.drain(); }
        window.location = "/patients/" + patientId + "/?queued=1";
      });
    }).catch(function (e) {
      if (window.console && console.error) console.error(e);
      window.alert("Could not queue visit offline. Please check your connection and try again.");
    });
  });
})();
