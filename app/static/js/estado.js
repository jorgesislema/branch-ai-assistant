// Estado compartido de filtros (Tarea A2): sucursal, periodo y comparacion.
//
// Prioridad al abrir una pantalla: lo que diga la direccion (?suc=&desde=
// &hasta=&comp=), luego lo guardado en sessionStorage, luego los ultimos
// 12 meses con datos (GET /api/status/rango). Cada cambio del usuario se
// guarda en sessionStorage y en la direccion (pushState) para que atras y
// adelante restauren cada paso. Los enlaces del menu llevan los filtros.
(function () {
  const CLAVE = "filtros_estado";
  const E = {};
  window.__estado = E;
  E.rango = null;
  E.listo = false;

  function leeURL() {
    try {
      const q = new URLSearchParams(window.location.search);
      const o = {};
      if (q.get("suc") !== null) o.suc = q.get("suc");
      if (q.get("desde")) o.desde = q.get("desde");
      if (q.get("hasta")) o.hasta = q.get("hasta");
      if (q.get("comp") !== null) o.comp = q.get("comp") === "1";
      return o;
    } catch (e) { return {}; }
  }

  function leeMemoria() {
    try {
      return JSON.parse(sessionStorage.getItem(CLAVE) || "{}");
    } catch (e) { return {}; }
  }

  function leeDOM() {
    const o = {};
    const s = document.getElementById("f-suc");
    const d = document.getElementById("f-desde");
    const h = document.getElementById("f-hasta");
    const c = document.getElementById("f-comp");
    if (s) o.suc = s.value || "";
    if (d) o.desde = d.value || "";
    if (h) o.hasta = h.value || "";
    if (c) o.comp = !!c.checked;
    const sm = document.getElementById("f-sucs");
    if (sm) o.sucs = [...sm.querySelectorAll("input:checked")].map((x) => x.value);
    return o;
  }

  function aURL(o) {
    const q = new URLSearchParams(window.location.search);
    ["suc", "desde", "hasta", "comp"].forEach((k) => q.delete(k));
    if (o.suc) q.set("suc", o.suc);
    if (o.desde) q.set("desde", o.desde);
    if (o.hasta) q.set("hasta", o.hasta);
    if (o.comp !== undefined) q.set("comp", o.comp ? "1" : "0");
    return "?" + q.toString();
  }

  function aplicaDOM(o) {
    const s = document.getElementById("f-suc");
    const d = document.getElementById("f-desde");
    const h = document.getElementById("f-hasta");
    const c = document.getElementById("f-comp");
    // La lista de sucursales la arma cada pantalla; si aun esta vacia se deja
    // pendiente y la pantalla la aplica con reaplica() despues de armarla.
    if (s && o.suc !== undefined && (o.suc === "" || s.options.length)) s.value = o.suc;
    [[d, o.desde], [h, o.hasta]].forEach(([sel, v]) => {
      if (sel && v) {
        if (![...sel.options].some((x) => x.value === v)) {
          const op = document.createElement("option");
          op.value = v;
          op.textContent = window.Formato ? window.Formato.mesCorto(v) : v;
          sel.appendChild(op);
        }
        sel.value = v;
      }
    });
    if (c && o.comp !== undefined) c.checked = !!o.comp;
    const sm = document.getElementById("f-sucs");
    if (sm && o.sucs) {
      sm.querySelectorAll("input").forEach((x) => { x.checked = o.sucs.includes(x.value); });
    }
  }

  // Las pantallas la llaman despues de armar la lista de sucursales.
  E.reaplica = function () {
    aplicaDOM(E.estado());
  };

  function defecto12() {
    // Ultimos 12 meses con datos. Sin datos no hay defecto posible.
    if (!E.rango || !E.rango.hasta) return {};
    const [yh, mh] = E.rango.hasta.split("-").map(Number);
    let y = yh, m = mh;
    for (let i = 0; i < 11; i++) { m--; if (m < 1) { m = 12; y--; } }
    const desde = String(y).padStart(4, "0") + "-" + String(m).padStart(2, "0");
    return { desde: E.rango.desde && desde < E.rango.desde ? E.rango.desde : desde, hasta: E.rango.hasta };
  }

  E.estado = function () {
    return Object.assign({ suc: "", comp: true }, leeMemoria());
  };

  E.guardar = function (o, empuja) {
    try { sessionStorage.setItem(CLAVE, JSON.stringify(o)); } catch (e) { /* memoria */ }
    try {
      if (empuja) window.history.pushState({ filtros: 1 }, "", aURL(o));
      else window.history.replaceState({ filtros: 1 }, "", aURL(o));
    } catch (e) { /* historial */ }
    E.enlaces();
    try { window.__filtrosActivos = o; } catch (e) { /* chat */ }
  };

  // Llamado por cada cambio del usuario en los filtros: guarda y viaja en el historial.
  E.cambio = function () {
    if (!E.listo || E._nav) return;
    E.guardar(leeDOM(), true);
  };

  E.enlaces = function () {
    const o = E.estado();
    const q = [];
    if (o.suc) q.push("suc=" + encodeURIComponent(o.suc));
    if (o.desde) q.push("desde=" + encodeURIComponent(o.desde));
    if (o.hasta) q.push("hasta=" + encodeURIComponent(o.hasta));
    if (o.comp !== undefined) q.push("comp=" + (o.comp ? "1" : "0"));
    if (!q.length) return;
    document.querySelectorAll('#lateral-nav a[href^="/"]').forEach((a) => {
      try {
        const u = new URL(a.getAttribute("href"), window.location.origin);
        const actual = new URLSearchParams(u.search);
        q.forEach((par) => {
          const [k, v] = par.split("=");
          actual.set(k, decodeURIComponent(v));
        });
        u.search = actual.toString();
        a.href = u.pathname + (u.search ? "?" + u.search : "");
      } catch (e) { /* enlace */ }
    });
  };

  E.atajo = function (nombre) {
    // Atajos calculados desde el ultimo mes con datos, no desde hoy.
    const fin = (E.rango && E.rango.hasta) || null;
    if (!fin) { window.UI.toast(window.__t("ui.sin_datos")); return null; }
    const [yf, mf] = fin.split("-").map(Number);
    const ym = (y, m) => String(y).padStart(4, "0") + "-" + String(m).padStart(2, "0");
    const menos = (y, m, n) => { m -= n; while (m < 1) { m += 12; y--; } return [y, m]; };
    let d, h;
    if (nombre === "mes") { d = fin; h = fin; }
    else if (nombre === "trimestre") { const [y, m] = menos(yf, mf, 2); d = ym(y, m); h = fin; }
    else if (nombre === "ano") { d = yf + "-01"; h = yf + "-12"; }
    else if (nombre === "anterior") { d = (yf - 1) + "-01"; h = (yf - 1) + "-12"; }
    else return null;
    return { desde: d, hasta: h };
  };

  E.inicio = async function () {
    try {
      const r = await fetch("/api/status/rango");
      if (r.ok) E.rango = await r.json();
    } catch (e) { /* sin sesion */ }
    const url = leeURL();
    const mem = leeMemoria();
    const hayURL = url.desde || url.hasta || url.suc !== undefined;
    let o;
    if (hayURL) {
      o = Object.assign({ suc: "", comp: true }, mem, url);
    } else if (mem.desde || mem.suc) {
      o = Object.assign({ suc: "", comp: true }, mem);
    } else {
      o = Object.assign({ suc: "", comp: true }, defecto12());
    }
    aplicaDOM(o);
    E.guardar(o, false);
    E.listo = true;
    return o;
  };

  E.limpiar = function () {
    try {
      sessionStorage.removeItem(CLAVE);
      sessionStorage.removeItem("carga_pendiente");
    } catch (e) { /* salida */ }
  };

  window.addEventListener("popstate", () => {
    if (!E.listo) return;
    // Atras y adelante restauran los filtros de cada paso sin crear entradas nuevas.
    E._nav = true;
    try {
      const o = Object.assign(E.estado(), leeURL());
      aplicaDOM(o);
      E.guardar(o, false);
      ["f-suc", "f-desde", "f-hasta", "f-comp"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.dispatchEvent(new Event("change"));
      });
      const sm = document.getElementById("f-sucs");
      if (sm) sm.dispatchEvent(new Event("change"));
    } finally {
      setTimeout(() => { E._nav = false; }, 0);
    }
  });
})();
