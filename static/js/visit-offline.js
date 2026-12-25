(function () {
  "use strict";
  var form = document.getElementById("visit-form");
  if (!form) return;
  var patientId = form.getAttribute("data-patient-id");
  if (!patientId) return;

  function q(name, root) { return (root || form).querySelector(name); }
  function trim(el) { return el ? el.value.trim() : ""; }

  function collectRows(selector, builder) {
    var inputs = form.querySelectorAll(selector);
    var rows = [];
    for (var i = 0; i < inputs.length; i++) {
      var first = trim(inputs[i]);
      if (!first) continue;
      var prefix = inputs[i].name.replace(/-[^-]+$/, "");
      var built = builder(prefix, inputs[i]);
      if (built) rows.push(built);
    }
    return rows;
  }

  function collectPrescriptions() {
    return collectRows('input[name^="prescriptions-"][name$="-drug_name"]', function (prefix, first) {
      var dosageEl = q('input[name="' + prefix + '-dosage"]');
      var daysEl = q('input[name="' + prefix + '-duration_days"]');
      var notesEl = q('input[name="' + prefix + '-notes"]');
      var days = null;
      if (daysEl && daysEl.value) {
        var n = parseInt(daysEl.value, 10);
        if (n > 0) days = n;
      }
      return {
        drug_name: trim(first),
        dosage: trim(dosageEl),
        duration_days: days,
        notes: trim(notesEl)
      };
    });
  }

  function collectLabs() {
    return collectRows('input[name^="lab_results-"][name$="-test_name"]', function (prefix, first) {
      var valEl = q('input[name="' + prefix + '-result_value"]');
      var unitEl = q('input[name="' + prefix + '-unit"]');
      var dateEl = q('input[name="' + prefix + '-result_date"]');
      var notesEl = q('input[name="' + prefix + '-notes"]');
      var dt = null;
      if (dateEl && dateEl.value) {
        try { dt = new Date(dateEl.value).toISOString(); } catch (e) { dt = null; }
      }
      return {
        test_name: trim(first),
        result_value: trim(valEl),
        unit: trim(unitEl),
        result_date: dt,
        reported_source: trim(q('input[name="' + prefix + '-reported_source"]')),
        notes: trim(notesEl)
      };
    });
  }

  function collectVaccinations() {
    return collectRows('input[name^="vaccinations-"][name$="-vaccine_name"]', function (prefix, first) {
      var dateEl = q('input[name="' + prefix + '-date_given"]');
      var doseEl = q('input[name="' + prefix + '-dose_number"]');
      var notesEl = q('input[name="' + prefix + '-notes"]');
      var dose = null;
      if (doseEl && doseEl.value) {
        var n = parseInt(doseEl.value, 10);
        if (n > 0) dose = n;
      }
      if (!dateEl || !dateEl.value) return null;
      return {
        vaccine_name: trim(first),
        date_given: dateEl.value,
        dose_number: dose,
        notes: trim(notesEl)
      };
    });
  }

  function buildPayload() {
    var facilityEl = q('select[name="facility"], input[name="facility"]');
    var dateEl = q('input[name="visit_date"]');
    var notesEl = q('[name="notes"]');
    var diagEl = q('[name="diagnosis"]');
    var visitDate;
    try { visitDate = new Date(dateEl.value).toISOString(); }
    catch (e) { visitDate = new Date().toISOString(); }
    return {
      patient_id: parseInt(patientId, 10),
      facility_id: facilityEl ? parseInt(facilityEl.value, 10) : null,
      visit_date: visitDate,
      notes: notesEl ? notesEl.value : "",
      diagnosis: diagEl ? diagEl.value : "",
      prescriptions: collectPrescriptions(),
      lab_results: collectLabs(),
      vaccinations: collectVaccinations()
    };
  }

  form.addEventListener("submit", function (ev) {
    if (!window.CarnetOutbox || !CarnetOutbox.isAvailable()) return;
    ev.preventDefault();
    var scope = form.dataset.offlineScope;
    if (!scope) { window.alert("This form is not bound to an approved offline account. Reload while connected."); return; }
    var payload = buildPayload();
    var labs = form.querySelectorAll('[data-formset="lab_results"] [data-rows] .formset-row');
    for (var i = 0; i < labs.length; i++) {
      var row = labs[i];
      var test = trim(q('input[name$="-test_name"]', row));
      var value = trim(q('input[name$="-result_value"]', row));
      var source = trim(q('input[name$="-reported_source"]', row));
      var hasData = Array.from(row.querySelectorAll('input:not([type="hidden"])')).some(function(el) { return trim(el); });
      if (hasData && (!test || (form.dataset.nursingOnly === "true" && (!value || !source)))) {
        window.alert(form.dataset.labValidation);
        return;
      }
    }
    if (!payload.facility_id) { window.alert("Please choose a facility first."); return; }
    Promise.resolve().then(function () {
      return CarnetOutbox.enqueue("visit", payload, form.elements.client_uuid.value, scope).then(function () {
        if (window.CarnetSync) { CarnetSync.refreshChip(); CarnetSync.drain(); }
        if (!navigator.onLine) window.alert("Saved in encrypted outbox. Reconnect to synchronize. / Enregistré hors ligne.");
        window.location = "/patients/" + patientId + "/?queued=1";
      });
    }).catch(function (e) {
      if (window.console && console.error) console.error(e);
      window.alert("Could not queue visit offline. Please check your connection and try again.");
    });
  });
})();
