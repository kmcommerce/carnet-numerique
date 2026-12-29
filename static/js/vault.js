(function (global) {
  "use strict";
  const slot = "carnet-vault-lease-v1";
  const marker = "carnet-vault-locked";
  const leaseDisabled = document.currentScript && document.currentScript.dataset.leaseEnabled === "false";
  let fetching;
  let deniedScope;
  function scopeCookie() {
    return (document.cookie.match(/(?:^|; )carnet_scope=([^;]*)/) || [])[1];
  }
  function sessionCookie() { return (document.cookie.match(/(?:^|; )carnet_lease_session=([^;]*)/) || [])[1]; }
  const lockedSession = "carnet-locked-session";
  function lock() {
    if (sessionCookie()) localStorage.setItem(lockedSession, sessionCookie());
    sessionStorage.removeItem(slot);
    localStorage.setItem(marker, String(Date.now()));
  }
  function lease() {
    let v;
    try { v = JSON.parse(sessionStorage.getItem(slot)); } catch (_) {}
    if (!v || v.scope !== scopeCookie() || (v.session && v.session !== sessionCookie()) || v.expires <= Date.now() ||
        v.issued < Number(localStorage.getItem(marker) || 0)) { sessionStorage.removeItem(slot); throw new Error("Offline vault locked"); }
    return v;
  }
  async function refresh() {
    const scope = scopeCookie();
    if (leaseDisabled || !scope || deniedScope === scope) {
      sessionStorage.removeItem(slot);
      throw new Error("Offline access unavailable; reload after authorization");
    }
    if (sessionCookie() && localStorage.getItem(lockedSession) === sessionCookie()) throw new Error("Sign out online and sign in again to unlock");
    if (!fetching) fetching = fetch("/api/v1/offline-lease/", {credentials:"same-origin", cache:"no-store"})
      .then(async res => {
        if (!res.ok) {
          if (res.status === 401 || res.status === 403) deniedScope = scope;
          sessionStorage.removeItem(slot); throw new Error("Offline access denied");
        }
        const v = await res.json();
        if (v.scope !== scopeCookie()) throw new Error("Account changed");
        v.issued = Date.now();
        v.session = sessionCookie();
        sessionStorage.setItem(slot, JSON.stringify(v));
        return v;
      }).finally(() => { fetching = null; });
    return fetching;
  }
  async function ready() {
    try { return lease(); } catch (_) {
      if (!navigator.onLine) throw new Error("Offline vault locked; reconnect and sign in");
      await refresh();
      return lease();
    }
  }
  async function key(v) {
    return crypto.subtle.importKey("raw", Uint8Array.from(atob(v.key), ch => ch.charCodeAt(0)), "AES-GCM", false, ["encrypt","decrypt"]);
  }
  async function seal(record, keyField, scope) {
    const v = await ready();
    if (scope && v.scope !== scope) throw new Error("Account changed");
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const aad = new TextEncoder().encode(v.scope + ":" + keyField + ":" + record[keyField]);
    const cipher = await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad}, await key(v),
      new TextEncoder().encode(JSON.stringify(record)));
    if (lease().scope !== v.scope) throw new Error("Account changed");
    return {[keyField]:record[keyField], status:record.status, iv:Array.from(iv), cipher:Array.from(new Uint8Array(cipher))};
  }
  async function unseal(record, keyField) {
    if (!record) return record;
    const v = lease();
    const aad = new TextEncoder().encode(v.scope + ":" + keyField + ":" + record[keyField]);
    const bytes = await crypto.subtle.decrypt({name:"AES-GCM",iv:new Uint8Array(record.iv),additionalData:aad},
      await key(v), new Uint8Array(record.cipher));
    if (lease().scope !== v.scope) throw new Error("Account changed");
    return JSON.parse(new TextDecoder().decode(bytes));
  }
  global.CarnetVault = {ready, refresh, lock, seal, unseal, current:lease,
    available:() => !!(global.indexedDB && global.crypto && crypto.subtle && !leaseDisabled && scopeCookie() && deniedScope !== scopeCookie())};
  // Refresh on authenticated pages only; the anonymous shell never requests a key.
  if (!leaseDisabled && scopeCookie() && navigator.onLine && !location.pathname.startsWith("/offline/")) refresh().catch(() => {});
  global.addEventListener("storage", e => { if(e.key===marker) sessionStorage.removeItem(slot); });
})(window);
