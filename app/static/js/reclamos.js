// Tablero Reclamos y satisfaccion: datos de /api/kpis y /api/reclamos/abiertos.
(function () {
  window.__reclamosStamp = 0;
  function filtros() {
    const s = document.getElementById("f-suc").value;
    return { suc: s ? [Number(s)] : [], desde: document.getElementById("f-desde").value + "-01", hasta: finMes(document.getElementById("f-hasta").value) };
  }
  function finMes(mm) { if (!/^\d{4}-\d{2}$/.test(mm || "")) return ""; const [y, m] = mm.split("-").map(Number); try { return new Date(y, m, 0).toISOString().slice(0, 10); } catch (e) { return ""; } }
  function qs(o) { return Object.entries(o).map(([k, v]) => encodeURIComponent(k) + "=" + encodeURIComponent(Array.isArray(v) ? v.join(",") : v)).join("&"); }
  function corto(id) { const c = (window.I18N_DICT && window.I18N_DICT.resumen && window.I18N_DICT.resumen.corto) || {}; return c[id] || id; }
  async function pide(ids, extra) {
    const f = filtros();
    const p = { ids: ids.join(","), desde: f.desde, hasta: f.hasta };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    Object.assign(p, extra || {});
    const r = await fetch("/api/kpis?" + qs(p));
    if (!r.ok) throw new Error("kpis");
    return r.json();
  }
  function da(dal) { const d = document.createElement("div"); d.className = "datos-al"; d.textContent = window.__t("resumen.datos_al") + " " + (dal || ""); return d; }
  function tarjeta(id, k, dal) {
    const el = document.getElementById("kpi-" + id);
    UI.tarjetaKPI(el, { titulo: corto(id), valor: k.value, unidad: k.unit, delta: k.delta_pct, mejorSi: (window.__MEJORSI || {})[id], estado: k.status, serie: k.trend, avisos: (k.alertas || []).map((a) => a[document.documentElement.lang === "en" ? "en" : "es"]), pie: window.__t("resumen.datos_al") + " " + (dal || "") });
    el.dataset.kpi = id;
    el.dataset.valor = k.value === null || k.value === undefined ? "" : String(k.value);
  }
  async function carga() {
    const _fd = document.getElementById("f-desde"), _fh = document.getElementById("f-hasta");
    if (!_fd || !_fd.value || !_fh || !_fh.value) return;
    const f = filtros();
    const sel = document.getElementById("f-suc");
    if (sel.options.length) {
      const t0 = [...sel.options].find((o) => o.value === "");
      if (t0) t0.textContent = window.__t("ui.todas");
    }
    const r = await pide(["reclamos_recibidos", "satisfaccion_promedio", "tiempo_medio_resolucion", "compensaciones_clientes", "tasa_resolucion_pct"]);
    const ks = r.kpis;
    window.__reclamosStamp++;
    ["reclamos_recibidos", "satisfaccion_promedio", "tiempo_medio_resolucion"].forEach((id) => tarjeta(id, ks[id], r.datos_al));
    window.__kpisVisibles = {};
    ["reclamos_recibidos", "satisfaccion_promedio", "tiempo_medio_resolucion", "compensaciones_clientes", "tasa_resolucion_pct"].forEach((id) => { if (ks[id]) window.__kpisVisibles[id] = ks[id].value; });
    UI.contexto("reclamos");
    document.getElementById("sin-datos").hidden = !["reclamos_recibidos"].every((id) => ks[id].value === null);
    porMes(f, r.datos_al);
    porTipo(f, "tipo", "p-tipo", r.datos_al);
    porTipo(f, "canal", "p-canal", r.datos_al);
    compensaciones(ks, r.datos_al);
    abiertos(r.datos_al);
  }
  async function porMes(f, dal) {
    const el = document.getElementById("p-mes");
    const cuerpo = UI.panel(el, window.__t("reclamos.por_mes"));
    const p = { ids: "reclamos_recibidos", desde: f.desde, hasta: f.hasta };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    const t = r.kpis.reclamos_recibidos.trend.filter((x) => x.valor !== null);
    if (!t.length) cuerpo.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.grafico(g, { xAxis: { type: "category", data: t.map((x) => x.mes) }, yAxis: {}, series: [{ type: "bar", data: t.map((x) => x.valor) }] });
    el.appendChild(da(dal));
  }
  async function porTipo(f, por, id, dal) {
    const el = document.getElementById(id);
    const cuerpo = UI.panel(el, por === "tipo" ? window.__t("reclamos.por_tipo") : window.__t("reclamos.por_canal"));
    const p = { ids: "reclamos_recibidos", desde: f.desde, hasta: f.hasta, por };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const tot = {};
    (r.kpis.reclamos_recibidos.desglose || []).forEach((d) => { tot[d.grupo] = (tot[d.grupo] || 0) + (d.valor || 0); });
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    if (!Object.keys(tot).length) cuerpo.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.grafico(g, { series: [{ type: "pie", data: Object.entries(tot).map(([k, v]) => ({ name: k, value: v })) }] });
    el.appendChild(da(dal));
  }
  function compensaciones(ks, dal) {
    const el = document.getElementById("p-comp");
    const cuerpo = UI.panel(el, window.__t("reclamos.comp"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      xAxis: { type: "category", data: ks.compensaciones_clientes.trend.map((p) => p.mes) },
      yAxis: {},
      series: [
        { type: "bar", name: window.__t("reclamos.comp_s"), data: ks.compensaciones_clientes.trend.map((p) => p.valor) },
        { type: "line", name: window.__t("reclamos.tasa_s"), data: ks.tasa_resolucion_pct.trend.map((p) => p.valor) },
      ],
    });
    el.appendChild(da(dal));
  }
  async function abiertos(dal) {
    const el = document.getElementById("p-abiertos");
    const cuerpo = UI.panel(el, window.__t("reclamos.abiertos"));
    const r = await (await fetch("/api/reclamos/abiertos")).json();
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    if (!r.abiertos.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else {
      const filas = r.abiertos.map((x) => ({ reclamo: x.reclamo, sucursal: "S" + x.sucursal, fecha: x.fecha, gravedad: x.gravedad, antiguedad: x.antiguedad_dias + (x.vencido ? " ■" : "") }));
      UI.tabla(t, ["reclamo", "sucursal", "fecha", "gravedad", "antiguedad"], filas, ["reclamo", "sucursal", "fecha", "gravedad", "antiguedad"].map((k) => window.__t("reclamos.h_" + k)));
    }
    el.appendChild(da(r.datos_al || dal));
  }
  document.addEventListener("DOMContentLoaded", async () => {
    await (window.__listo || Promise.resolve());
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    const sel = document.getElementById("f-suc");
    if (!sel.options.length) {
      const todas = document.createElement("option");
      todas.value = "";
      sel.appendChild(todas);
      [1, 2, 3, 4, 5].forEach((s) => { const o = document.createElement("option"); o.value = String(s); o.textContent = "S" + s; sel.appendChild(o); });
    }
    const t0 = [...sel.options].find((x) => x.value === "");
    if (t0) t0.textContent = window.__t("ui.todas");
    try { await window.__estadoListo; } catch (e) { /* sin estado */ }
    if (window.__estado) window.__estado.reaplica();
    ["f-suc", "f-desde", "f-hasta"].forEach((id) => document.getElementById(id).addEventListener("change", carga));
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    carga();
  });
})();
