// Comparador de sucursales: radar normalizado y tabla lado a lado (2 a 4).
(function () {
  window.__comparadorStamp = 0;
  const IDS = ["ingresos_subtotal", "margen_operativo_pct", "disponibilidad_pct", "ausentismo_pct", "satisfaccion_promedio"];
  function filtros() {
    const sels = [...document.querySelectorAll("#f-sucs input:checked")].map((x) => Number(x.value));
    const ver = document.getElementById("f-inactivas").checked;
    return { sels, ver, desde: document.getElementById("f-desde").value + "-01", hasta: finMes(document.getElementById("f-hasta").value) };
  }
  function finMes(mm) { if (!/^\d{4}-\d{2}$/.test(mm || "")) return ""; const [y, m] = mm.split("-").map(Number); try { return new Date(y, m, 0).toISOString().slice(0, 10); } catch (e) { return ""; } }
  function qs(o) { return Object.entries(o).map(([k, v]) => encodeURIComponent(k) + "=" + encodeURIComponent(Array.isArray(v) ? v.join(",") : v)).join("&"); }
  async function carga() {
    const _fd = document.getElementById("f-desde"), _fh = document.getElementById("f-hasta");
    if (!_fd || !_fd.value || !_fh || !_fh.value) return;
    const f = filtros();
    if (f.sels.length < 2 || f.sels.length > 4) {
      document.getElementById("sin-datos").hidden = false;
      return;
    }
    document.getElementById("sin-datos").hidden = true;
    const vals = {};
    const ok = [];
    let dal = "";
    for (const s of f.sels) {
      try {
        const r = await (await fetch("/api/kpis?" + qs({ ids: IDS.join(","), desde: f.desde, hasta: f.hasta, sucursales: String(s) }))).json();
        if (!r.kpis) continue;
        vals[s] = r.kpis;
        ok.push(s);
        dal = r.datos_al || dal;
      } catch (e) { /* sin permiso: se omite */ }
    }
    if (ok.length < 2) {
      document.getElementById("sin-datos").hidden = false;
      return;
    }
    window.__comparadorStamp++;
    window.__kpisVisibles = {};
    ok.forEach((s) => IDS.forEach((id) => { if (vals[s][id]) window.__kpisVisibles["S" + s + "." + id] = vals[s][id].value; }));
    UI.contexto("comparador");
    radar(ok, vals, dal);
    tabla(ok, vals, dal);
  }
  function norm(v, lo, hi, inv) {
    if (v === null || v === undefined || hi === lo) return 0;
    let n = 100 * (v - lo) / (hi - lo);
    return inv ? 100 - n : n;
  }
  function radar(sels, vals, dal) {
    const el = document.getElementById("p-radar");
    const cuerpo = UI.panel(el, window.__t("comparador.radar"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    const inv = { ausentismo_pct: true };
    const ejes = IDS.map((id) => {
      const vs = sels.map((s) => vals[s][id].value).filter((v) => v !== null);
      const lo = Math.min(...(vs.length ? vs : [0]));
      const hi = Math.max(...(vs.length ? vs : [1]));
      return { id, lo, hi };
    });
    const corto = { ingresos_subtotal: window.__t("resumen.corto.ingresos_subtotal"), margen_operativo_pct: window.__t("resumen.corto.margen_operativo_pct"), disponibilidad_pct: window.__t("resumen.corto.disponibilidad_pct"), ausentismo_pct: window.__t("resumen.corto.ausentismo_pct"), satisfaccion_promedio: window.__t("resumen.corto.satisfaccion_promedio") };
    UI.grafico(g, {
      radar: { indicator: IDS.map((id) => ({ name: corto[id] || id, max: 100 })) },
      series: [{ type: "radar", data: sels.map((s) => ({ name: "S" + s, value: ejes.map((e) => Math.round(norm(vals[s][e.id].value, e.lo, e.hi, !!inv[e.id]) * 10) / 10) })) }],
    });
    el.appendChild(da(dal));
  }
  function tabla(sels, vals, dal) {
    const el = document.getElementById("p-tabla");
    const cuerpo = UI.panel(el, window.__t("comparador.lado"));
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    const filas = IDS.map((id) => {
      const r = { kpi: window.__t("resumen.corto." + id) || id };
      sels.forEach((s) => { r["S" + s] = vals[s][id].value; });
      return r;
    });
    UI.tabla(t, ["kpi", ...sels.map((s) => "S" + s)], filas, [window.__t("comparador.h_kpi"), ...sels.map((s) => "S" + s)]);
    el.appendChild(da(dal));
    const li = document.getElementById("p-lista");
    const cl = UI.panel(li, window.__t("comparador.sucursales"));
    cl.innerHTML = sels.map((s) => `<div>S${s}${[6, 7, 8].includes(s) ? " (" + window.__t("comparador.inactiva") + ")" : ""}</div>`).join("");
    li.appendChild(da(dal));
  }
  function da(dal) { const d = document.createElement("div"); d.className = "datos-al"; d.textContent = window.__t("resumen.datos_al") + " " + (dal || ""); return d; }
  async function sucursales() {
    const cont = document.getElementById("f-sucs");
    cont.innerHTML = "";
    for (let s = 1; s <= 8; s++) {
      let permitida = true;
      try {
        const r = await fetch("/api/kpis?" + qs({ ids: "ingresos_subtotal", desde: "2027-01-01", hasta: "2027-01-31", sucursales: String(s) }));
        permitida = r.ok;
      } catch (e) {
        permitida = false;
      }
      const lab = document.createElement("label");
      const inactiva = s >= 6;
      lab.innerHTML = `<input type="checkbox" value="${s}"${s <= 2 && permitida ? " checked" : ""}${inactiva ? ' data-inactiva="1"' : ""}${permitida ? "" : " disabled"}> S${s}${inactiva ? " (" + window.__t("comparador.inactiva") + ")" : ""}${permitida ? "" : " (" + window.__t("comparador.sin_permiso") + ")"}`;
      cont.appendChild(lab);
    }
    aplicaInactivas();
  }
  function aplicaInactivas() {
    const ver = document.getElementById("f-inactivas").checked;
    document.querySelectorAll('#f-sucs input[data-inactiva="1"]').forEach((x) => {
      x.disabled = !ver;
      if (!ver) x.checked = false;
    });
  }
  document.addEventListener("DOMContentLoaded", async () => {
    await (window.__listo || Promise.resolve());
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    await sucursales();
    try { await window.__estadoListo; } catch (e) { /* sin estado */ }
    if (window.__estado) window.__estado.reaplica();
    document.getElementById("f-sucs").addEventListener("change", carga);
    document.getElementById("f-inactivas").addEventListener("change", () => { aplicaInactivas(); carga(); });
    ["f-desde", "f-hasta"].forEach((id) => document.getElementById(id).addEventListener("change", carga));
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    carga();
  });
})();
