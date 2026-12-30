(function () {
  var input = document.getElementById("invite-token");
  if (!input) return;
  if (location.hash.length > 1) {
    input.value = location.hash.slice(1);
    history.replaceState(null, "", location.pathname);
  }
  if (input.value) document.getElementById("token-label").hidden = true;
})();
