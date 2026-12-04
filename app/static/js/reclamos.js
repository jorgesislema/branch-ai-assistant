// Tablero Reclamos y satisfaccion: datos de /api/kpis y /api/reclamos/abiertos.
(function () {
  window.__reclamosStamp = 0;
  function filtros() {
    const s = document.getElementById("f-suc").value;
    return { suc: s ? [Number(s)] : [], desde: document.getElementById("f-desde").value + "-01", hasta: finMes(document.getElementById("f-hasta").value) };
  }
  function finMes(mm) { const [y, m] = mm.split("-").map(Number); return new Date(y, m, 0).toISOString().slice(0, 10); }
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
    UI.tarjetaKPI(el, { titulo: corto(id), valor: k.value, unidad: k.unit, delta: k.delta_pct, estado: k.status, serie: k.trend });
    el.dataset.kpi = id;
    el.dataset.valor = k.value === null || k.value === undefined ? "" : String(k.value);
    el.appendChild(da(dal));
  }
  async function carga() {
    const f = filtros();
    const sel = document.getElementById("f-suc");
    if (sel.options.length) sel.options[0].textContent = window.__t("ui.todas");
    const r = await pide(["reclamos_recibidos", "satisfaccion_promedio", "tiempo_medio_resolucion", "compensaciones_clientes", "tasa_resolucion_pct"]);
    const ks = r.kpis;
    window.__reclamosStamp++;
    ["reclamos_recibidos", "satisfaccion_promedio", "tiempo_medio_resolucion"].forEach((id) => tarjeta(id, ks[id], r.datos_al));
    document.getElementById("sin-datos").hidden = !["reclamos_recibidos"].every((id) => ks[id].value === null);
    porMes(f, r.datos_al);
    porTipo(f, "tipo", "p-tipo", r.datos_al);
    porTipo(f, "canal", "p-canal", r.datos_al);
    compensaciones(ks, r.datos_al);
    abiertos(r.datos_al);
  }
  async function porMes(f, dal) {
    const el = document.getElementById("p-mes");
    const cuerpo = UI.panel(el, "Reclamos por mes");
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
    const cuerpo = UI.panel(el, por === "tipo" ? "Por tipo" : "Por canal");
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
    const cuerpo = UI.panel(el, "Compensaciones y resolución");
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      xAxis: { type: "category", data: ks.compensaciones_clientes.trend.map((p) => p.mes) },
      yAxis: {},
      series: [
        { type: "bar", name: "comp", data: ks.compensaciones_clientes.trend.map((p) => p.valor) },
        { type: "line", name: "tasa", data: ks.tasa_resolucion_pct.trend.map((p) => p.valor) },
      ],
    });
    el.appendChild(da(dal));
  }
  async function abiertos(dal) {
    const el = document.getElementById("p-abiertos");
    const cuerpo = UI.panel(el, "Abiertos por antigüedad");
    const r = await (await fetch("/api/reclamos/abiertos")).json();
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    if (!r.abiertos.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else {
      const filas = r.abiertos.map((x) => ({ reclamo: x.reclamo, sucursal: "S" + x.sucursal, fecha: x.fecha, gravedad: x.gravedad, antiguedad: x.antiguedad_dias + (x.vencido ? " ■" : "") }));
      UI.tabla(t, ["reclamo", "sucursal", "fecha", "gravedad", "antiguedad"], filas);
    }
    el.appendChild(da(r.datos_al || dal));
  }
  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("menu").addEventListener("click", () => document.getElementById("lateral").classList.toggle("cerrada"));
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    const sel = document.getElementById("f-suc");
    const todas = document.createElement("option");
    todas.value = "";
    sel.appendChild(todas);
    [1, 2, 3, 4, 5].forEach((s) => { const o = document.createElement("option"); o.value = String(s); o.textContent = "S" + s; sel.appendChild(o); });
    ["f-suc", "f-desde", "f-hasta"].forEach((id) => document.getElementById(id).addEventListener("change", carga));
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    carga();
  });
})();
