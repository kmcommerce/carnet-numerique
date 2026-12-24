(function () {
  "use strict";
  var form = document.getElementById("patient-form");
  if (!form) return;

  function field(name) { return form.querySelector('[name="' + name + '"]'); }
  function val(name) { var el = field(name); return el ? el.value.trim() : ""; }
  function radio(name) { var el = form.querySelector('[name="' + name + '"]:checked'); return el ? el.value : ""; }
  function checked(name) { var el = field(name); return !!(el && el.checked); }

  function buildPayload() {
    return {
      first_name: val("first_name"),
      last_name: val("last_name"),
      date_of_birth: val("date_of_birth"),
      sex: radio("sex"),
      phone: val("phone"),
      national_id: val("national_id"),
      quartier: val("quartier"),
      city: val("city"),
      region: val("region"),
      landmark: val("landmark"),
      address_notes: val("address_notes"),
      consent_status: radio("consent_status"),
      consent_cannot_reason: val("consent_cannot_reason"),
      data_sharing_consent: checked("data_sharing_consent") ? "on" : ""
    };
  }

  form.addEventListener("submit", function (ev) {
    if (!window.CarnetOutbox || !CarnetOutbox.isAvailable()) return;
    ev.preventDefault();
    var scope = form.dataset.offlineScope;
    if (!scope) { window.alert("This form is not bound to an approved offline account. Reload while connected."); return; }
    var payload = buildPayload();
    Promise.resolve().then(function () {
      return CarnetOutbox.enqueue("patient", payload, form.elements.client_uuid.value, scope).then(function () {
        if (window.CarnetSync) { CarnetSync.refreshChip(); CarnetSync.drain(); }
        if (!navigator.onLine) window.alert("Saved in encrypted outbox. Reconnect to synchronize. / Enregistré hors ligne.");
        window.location = "/home/?queued=1";
      });
    }).catch(function (e) {
      if (window.console && console.error) console.error(e);
      window.alert("Could not queue patient offline. Please check your connection and try again.");
    });
  });
})();
