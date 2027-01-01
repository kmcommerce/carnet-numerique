(function () {
    var sel = document.getElementById('facilitySelect');
    var box = document.getElementById('statusNotice');
    var btn = document.getElementById('submitBtn');
    if (!sel || !box) return;

    function update() {
      var opt = sel.options[sel.selectedIndex];
      var status = opt ? opt.dataset.status : '';
      var locked = (status === 'pending' || status === 'blocked');
      if (status === 'pending') {
        box.className = 'warn';
        box.textContent = sel.dataset.pendingPrefix + ' ' + (opt.dataset.label || opt.textContent.trim()) + '. ' + sel.dataset.pendingSuffix;
        box.hidden = false;
      } else if (status === 'blocked') {
        box.className = 'blocked';
        box.textContent = sel.dataset.blockedPrefix + ' ' + (opt.dataset.label || opt.textContent.trim()) + '. ' + sel.dataset.blockedSuffix;
        box.hidden = false;
      } else {
        box.hidden = true;
      }
      if (btn) btn.disabled = locked;
    }

    sel.addEventListener('change', update);
    update();
  })();
