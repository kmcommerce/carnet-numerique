(function () {
  "use strict";
  var root = document.getElementById("offline-content");
  if (!root) return;

  // Read inline translation payload emitted by the /offline/patient/ view.
  var i18nPayload = { lang: "", translations: {} };
  try {
    var i18nEl = document.getElementById("carnet-offline-i18n");
    if (i18nEl) i18nPayload = JSON.parse(i18nEl.textContent) || i18nPayload;
  } catch (e) { /* fall back to defaults below */ }

  // Hardcoded English defaults so stale cached pages still render readable text.
  var DEFAULTS_EN = {
    "offline.reader.title": "Cached patient records",
    "offline.reader.subtitle": "Read-only copies stored on this device.",
    "offline.reader.loading": "Loading cached records…",
    "offline.reader.no_records": "No cached records yet.",
    "offline.reader.cannot_read": "Could not read local cache.",
    "offline.reader.banner": "Offline read-only copy — cached %(date)s",
    "offline.reader.back": "← Cached records",
    "offline.reader.not_cached_title": "Not cached offline",
    "offline.reader.not_cached_body": "Patient #%(id)s is not cached on this device.",
    "offline.reader.not_cached_short": "#%(id)s (not cached yet)",
    "offline.reader.info": "Information",
    "offline.reader.code": "Code",
    "offline.reader.phone": "Phone",
    "offline.reader.dob": "Date of birth",
    "offline.reader.sex": "Sex",
    "offline.reader.region": "Region",
    "offline.reader.consent": "Consent",
    "offline.reader.visits": "Visits",
    "offline.reader.no_visits": "No visits cached.",
    "offline.reader.vaccinations": "Vaccinations",
    "offline.reader.no_vaccinations": "No vaccinations cached.",
    "offline.reader.diagnosis": "Diagnosis: %(text)s",
    "offline.reader.medicines": "Medicines: %(list)s",
    "offline.reader.labs": "Labs: %(list)s",
    "offline.reader.dose": "Dose",
    "offline.reader.days_short": "d"
  };

  function currentLang() {
    return (i18nPayload.lang || (document.documentElement.lang || "en").split("-")[0] || "en").toLowerCase();
  }

  function T(key, vars) {
    var lang = currentLang();
    var dict = (i18nPayload.translations && (i18nPayload.translations[lang] || i18nPayload.translations.en)) || {};
    var enDict = (i18nPayload.translations && i18nPayload.translations.en) || {};
    var text = dict[key];
    if (!text) text = enDict[key];
    if (!text) text = DEFAULTS_EN[key];
    if (!text) text = key;
    if (vars) {
      Object.keys(vars).forEach(function (name) {
        text = text.split("%(" + name + ")s").join(String(vars[name]));
      });
    }
    return text;
  }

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
      var lang = currentLang();
      var opts = dateOnly ? { dateStyle: "medium" } : { dateStyle: "medium", timeStyle: "short" };
      return new Intl.DateTimeFormat(lang, opts).format(d);
    } catch (e) { return String(value); }
  }

  function clearRoot() { while (root.firstChild) root.removeChild(root.firstChild); }

  function renderPatient(rec) {
    clearRoot();
    var snap = rec.snapshot || {};
    var p = snap.patient || {};
    var displayName = p.full_name || ((p.first_name || "") + " " + (p.last_name || "")).trim();
    document.title = (displayName || T("offline.reader.title")) + " — Carnet Numérique";

    var back = node("a", T("offline.reader.back"), "back");
    back.href = "/offline/patient/";
    root.appendChild(back);

    var banner = node("div", T("offline.reader.banner", { date: fmtDate(rec.updated_at) }), "banner");
    root.appendChild(banner);

    root.appendChild(node("h1", displayName || T("offline.reader.title")));
    root.appendChild(node("p", T("offline.reader.code") + ": " + (p.patient_code || "—"), "muted"));

    var info = node("div", null, "card");
    info.appendChild(node("h2", T("offline.reader.info")));
    var dl = node("dl", null, "kv");
    function kv(k, v) { dl.appendChild(node("dt", k)); dl.appendChild(node("dd", v == null || v === "" ? "—" : v)); }
    kv(T("offline.reader.phone"), p.phone_display || p.phone);
    kv(T("offline.reader.dob"), p.date_of_birth ? fmtDate(p.date_of_birth, true) : "—");
    kv(T("offline.reader.sex"), p.sex_display);
    kv(T("offline.reader.region"), p.region_display);
    kv(T("offline.reader.consent"), p.consent_status_display);
    info.appendChild(dl);
    root.appendChild(info);

    var visitsCard = node("div", null, "card");
    visitsCard.appendChild(node("h2", T("offline.reader.visits") + " (" + ((snap.visits || []).length) + ")"));
    var visits = snap.visits || [];
    if (!visits.length) {
      visitsCard.appendChild(node("p", T("offline.reader.no_visits"), "muted"));
    } else {
      visits.forEach(function (v) {
        var item = node("div", null, "item");
        item.appendChild(node("div", fmtDate(v.visit_date), "strong"));
        item.appendChild(node("div", (v.facility_name || v.facility_code || ""), "muted small"));
        if (v.diagnosis) item.appendChild(node("div", T("offline.reader.diagnosis", { text: v.diagnosis })));
        if (v.prescriptions && v.prescriptions.length) {
          var medsList = v.prescriptions.map(function (pr) {
            return pr.drug_name + (pr.dosage ? " (" + pr.dosage + ")" : "") +
              (pr.duration_days ? " · " + pr.duration_days + T("offline.reader.days_short") : "");
          }).join(", ");
          item.appendChild(node("div", T("offline.reader.medicines", { list: medsList }), "small"));
        }
        if (v.lab_results && v.lab_results.length) {
          var labsList = v.lab_results.map(function (l) {
            return l.test_name + (l.result_value ? ": " + l.result_value : "") + (l.unit ? " " + l.unit : "") + (l.reported_source ? " — Source: " + l.reported_source : "");
          }).join(", ");
          item.appendChild(node("div", T("offline.reader.labs", { list: labsList }), "small"));
        }
        visitsCard.appendChild(item);
      });
    }
    root.appendChild(visitsCard);

    var vacCard = node("div", null, "card");
    vacCard.appendChild(node("h2", T("offline.reader.vaccinations") + " (" + ((snap.vaccinations || []).length) + ")"));
    var vacs = snap.vaccinations || [];
    if (!vacs.length) {
      vacCard.appendChild(node("p", T("offline.reader.no_vaccinations"), "muted"));
    } else {
      vacs.forEach(function (v) {
        vacCard.appendChild(node("div",
          v.vaccine_name + " — " + fmtDate(v.date_given, true) +
          (v.dose_number ? " · " + T("offline.reader.dose") + " " + v.dose_number : ""),
          "item"));
      });
    }
    root.appendChild(vacCard);
  }

  function renderMissing(id) {
    clearRoot();
    root.appendChild(node("h1", T("offline.reader.not_cached_title")));
    root.appendChild(node("p", T("offline.reader.not_cached_body", { id: id }), "muted"));
    var a = node("a", T("offline.reader.back"), "back");
    a.href = "/offline/patient/";
    root.appendChild(a);
  }

  function renderList() {
    clearRoot();
    document.title = T("offline.reader.title") + " — Carnet Numérique";
    root.appendChild(node("h1", T("offline.reader.title")));
    root.appendChild(node("p", T("offline.reader.subtitle"), "muted"));

    Promise.all([
      window.CarnetCache ? CarnetCache.listPatients() : [],
      window.CarnetCache ? CarnetCache.getRecentList() : []
    ]).then(function (res) {
      CarnetVault.current();
      var fromPatients = res[0] || [];
      var fromRecent = res[1] || [];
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
        root.appendChild(node("p", T("offline.reader.no_records"), "muted"));
        return;
      }
      var list = node("div", null, "card");
      rows.forEach(function (r) {
        var a = node("a", null, "row");
        a.href = "/patients/" + r.id + "/";
        a.appendChild(node("span", r.name, "strong"));
        var label = r.cached ? (r.code || "") : (r.code ? r.code + " " : "") + T("offline.reader.not_cached_short", { id: r.id });
        a.appendChild(node("span", label, "muted small"));
        list.appendChild(a);
      });
      root.appendChild(list);
    }).catch(function () {
      root.appendChild(node("p", T("offline.reader.cannot_read"), "muted"));
    });
  }

  function lockIfExpired() {
    try { CarnetVault.current(); } catch (_) {
      root.replaceChildren(node("p", T("offline.reader.cannot_read"), "muted"));
    }
  }
  window.addEventListener("storage", lockIfExpired);
  document.addEventListener("visibilitychange", lockIfExpired);
  setInterval(lockIfExpired, 5000);

  // Replace the initial "Loading…" placeholder text with localized text.
  var initial = root.firstChild;
  if (initial && initial.classList && initial.classList.contains("muted")) {
    initial.textContent = T("offline.reader.loading");
  }

  var m = location.pathname.match(/^\/patients\/(\d+)\/$/);
  if (m) {
    var id = Number(m[1]);
    if (window.CarnetCache) {
      CarnetCache.getPatient(id).then(function (rec) {
        CarnetVault.current();
        if (rec) renderPatient(rec); else renderMissing(id);
      }).catch(function () { renderMissing(id); });
    } else {
      renderMissing(id);
    }
  } else {
    renderList();
  }
})();
