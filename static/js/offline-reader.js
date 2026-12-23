(function () {
  "use strict";
  var root = document.getElementById("offline-content");
  if (!root) return;

  function node(tag, text, cls) {
    var el = document.createElement(tag);
    if (text != null) el.textContent = String(text);
    if (cls) el.className = cls;
    return el;
  }

  function fmtDate(value, dateOnly) {
    if (!value) return "—";
    try {
      var d = new Date(value);
      var lang = document.documentElement.lang || "fr";
      var opts = dateOnly ? { dateStyle: "medium" } : { dateStyle: "medium", timeStyle: "short" };
      return new Intl.DateTimeFormat(lang, opts).format(d);
    } catch (e) { return String(value); }
  }

  function clearRoot() { while (root.firstChild) root.removeChild(root.firstChild); }

  function renderPatient(rec) {
    clearRoot();
    var snap = rec.snapshot || {};
    var p = snap.patient || {};
    document.title = (p.full_name || p.first_name || "Patient") + " — " + document.title;

    var back = node("a", "← Cached records", "back");
    back.href = "/offline/patient/";
    root.appendChild(back);

    var banner = node("div", "Offline read-only copy — cached " + fmtDate(rec.updated_at), "banner");
    root.appendChild(banner);

    var h1 = node("h1", (p.full_name || ((p.first_name || "") + " " + (p.last_name || "")).trim()), null);
    root.appendChild(h1);
    root.appendChild(node("p", "Code: " + (p.patient_code || "—"), "muted"));

    var info = node("div", null, "card");
    info.appendChild(node("h2", "Information", null));
    var dl = node("dl", null, "kv");
    function kv(k, v) { dl.appendChild(node("dt", k)); dl.appendChild(node("dd", v == null || v === "" ? "—" : v)); }
    kv("Phone", p.phone_display || p.phone);
    kv("Date of birth", p.date_of_birth ? fmtDate(p.date_of_birth, true) : "—");
    kv("Sex", p.sex_display);
    kv("Region", p.region_display);
    kv("Consent", p.consent_status_display);
    info.appendChild(dl);
    root.appendChild(info);

    var visitsCard = node("div", null, "card");
    visitsCard.appendChild(node("h2", "Visits (" + ((snap.visits || []).length) + ")", null));
    var visits = snap.visits || [];
    if (!visits.length) {
      visitsCard.appendChild(node("p", "No visits cached.", "muted"));
    } else {
      visits.forEach(function (v) {
        var item = node("div", null, "item");
        item.appendChild(node("div", fmtDate(v.visit_date), "strong"));
        item.appendChild(node("div", (v.facility_name || v.facility_code || ""), "muted small"));
        if (v.diagnosis) item.appendChild(node("div", "Diagnosis: " + v.diagnosis));
        if (v.prescriptions && v.prescriptions.length) {
          item.appendChild(node("div", "Medicines: " + v.prescriptions.map(function (pr) {
            return pr.drug_name + (pr.dosage ? " (" + pr.dosage + ")" : "") +
              (pr.duration_days ? " · " + pr.duration_days + "d" : "");
          }).join(", "), "small"));
        }
        if (v.lab_results && v.lab_results.length) {
          item.appendChild(node("div", "Labs: " + v.lab_results.map(function (l) {
            return l.test_name + (l.result_value ? ": " + l.result_value : "");
          }).join(", "), "small"));
        }
        visitsCard.appendChild(item);
      });
    }
    root.appendChild(visitsCard);

    var vacCard = node("div", null, "card");
    vacCard.appendChild(node("h2", "Vaccinations (" + ((snap.vaccinations || []).length) + ")", null));
    var vacs = snap.vaccinations || [];
    if (!vacs.length) {
      vacCard.appendChild(node("p", "No vaccinations cached.", "muted"));
    } else {
      vacs.forEach(function (v) {
        vacCard.appendChild(node("div", v.vaccine_name + " — " + fmtDate(v.date_given, true) +
          (v.dose_number ? " · Dose " + v.dose_number : ""), "item"));
      });
    }
    root.appendChild(vacCard);
  }

  function renderMissing(id) {
    clearRoot();
    root.appendChild(node("h1", "Not cached offline", null));
    root.appendChild(node("p", "Patient #" + id + " is not cached on this device. Open the record while online to cache it.", "muted"));
    var a = node("a", "← Cached records", "back");
    a.href = "/offline/patient/";
    root.appendChild(a);
  }

  function renderList() {
    clearRoot();
    document.title = "Cached patients — Carnet Numérique";
    root.appendChild(node("h1", "Cached patient records", null));
    root.appendChild(node("p", "Read-only copies stored on this device. Open a record while online to cache it.", "muted"));

    var fromPatients = [];
    var fromRecent = [];
    Promise.all([
      window.CarnetCache ? CarnetCache.listPatients() : [],
      window.CarnetCache ? CarnetCache.getRecentList() : []
    ]).then(function (res) {
      fromPatients = res[0] || [];
      fromRecent = res[1] || [];
      var seen = {};
      var rows = [];
      fromPatients.forEach(function (r) {
        var p = (r.snapshot && r.snapshot.patient) || {};
        rows.push({
          id: r.id,
          code: p.patient_code || "",
          name: ((p.first_name || "") + " " + (p.last_name || "")).trim() || ("#" + r.id),
          cached: true
        });
        seen[r.id] = true;
      });
      fromRecent.forEach(function (p) {
        if (seen[p.id]) return;
        rows.push({
          id: p.id,
          code: p.patient_code || "",
          name: ((p.first_name || "") + " " + (p.last_name || "")).trim() || ("#" + p.id),
          cached: false
        });
      });
      if (!rows.length) {
        root.appendChild(node("p", "No cached records yet. Open a patient record while online to cache it.", "muted"));
        return;
      }
      var list = node("div", null, "card");
      rows.forEach(function (r) {
        var a = node("a", null, "row");
        a.href = "/patients/" + r.id + "/";
        a.appendChild(node("span", r.name, "strong"));
        a.appendChild(node("span", r.code + (r.cached ? "" : " (not cached yet)"), "muted small"));
        list.appendChild(a);
      });
      root.appendChild(list);
    }).catch(function () {
      root.appendChild(node("p", "Could not read local cache.", "muted"));
    });
  }

  var m = location.pathname.match(/^\/patients\/(\d+)\/$/);
  if (m) {
    var id = Number(m[1]);
    if (window.CarnetCache) {
      CarnetCache.getPatient(id).then(function (rec) {
        if (rec) renderPatient(rec); else renderMissing(id);
      }).catch(function () { renderMissing(id); });
    } else {
      renderMissing(id);
    }
  } else {
    renderList();
  }
})();
