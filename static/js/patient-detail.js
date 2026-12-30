window.addEventListener("load", function () {
  var target = document.querySelector("[data-cache-patient-id]");
  var id = target && Number(target.dataset.cachePatientId);
  if (Number.isSafeInteger(id) && id > 0 && window.CarnetCache && CarnetCache.capturePatientSnapshot) {
    CarnetCache.capturePatientSnapshot(id).catch(function () {});
  }
});
