document.querySelectorAll('[data-formset]').forEach(function (block) {
  var prefix = block.dataset.formset;
  var total = document.getElementById('id_' + prefix + '-TOTAL_FORMS');
  var addBtn = block.querySelector('[data-add-row]');
  var template = block.querySelector('template[data-template]');
  var rows = block.querySelector('[data-rows]');
  if (!total || !addBtn || !template || !rows) return;
  addBtn.addEventListener('click', function () {
    var idx = parseInt(total.value, 10);
    var html = template.innerHTML.replace(/__prefix__/g, idx);
    var wrapper = document.createElement('div');
    wrapper.innerHTML = html.trim();
    rows.appendChild(wrapper.firstChild);
    total.value = idx + 1;
  });
});
