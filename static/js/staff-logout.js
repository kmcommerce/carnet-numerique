(function () {
  var f = document.getElementById("logout-form");
  if (!f) return;
  f.addEventListener("submit", function (ev) {
    if (window.CarnetVault) CarnetVault.lock();
    // Encrypted pending entries remain available to this same staff account upon reauthentication.
  });
})();
