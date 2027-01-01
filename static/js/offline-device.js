document.addEventListener("DOMContentLoaded", async function () {
  const root = document.getElementById("device-queue");
  async function show() {
    root.replaceChildren();
    try {
      const lease = await CarnetVault.ready();
      const rows = [...await CarnetOutbox.listPending(), ...await CarnetOutbox.listFailed()];
      if (!rows.length) root.textContent = root.dataset.empty;
      for (const item of rows) {
        const row = document.createElement("div");
        row.className = "device-queue-item";
        row.textContent = item.type + " — " + item.created_at + " — " + item.status + " — " + item.client_uuid + " ";
        if (item.status === "error") {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "btn btn-secondary";
          button.textContent = root.dataset.retry;
          button.addEventListener("click", async () => {
            try {
              await CarnetOutbox.update(item.client_uuid, {status:"pending", last_error:null}, lease.scope);
              await CarnetSync.drain();
              await show();
            } catch (_) { root.textContent = root.dataset.relogin; }
          });
          row.append(button);
        }
        root.append(row);
      }
    } catch (_) { root.textContent = root.dataset.locked; }
  }
  await show();
});
