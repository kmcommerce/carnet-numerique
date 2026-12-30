window.addEventListener("load", function () {
  if (window.CarnetCache && CarnetCache.captureRecentPatients) {
    CarnetCache.captureRecentPatients().catch(function () {});
  }
});
