// Tablero Gastos: por tipo, agua/luz/internet con tendencia, proveedores, presupuesto.
(function () {
  window.__gastosStamp = 0;
  function filtros() {
    const s = document.getElementById("f-suc").value;
    return { suc: s ? [Number(s)] : [], desde: document.getElementById("f-desde").value + "-01", hasta: finMes(document.getElementById("f-hasta").value) };
  }
  function finMes(mm) { const [y, m] = mm.split("-").map(Number); return new Date(y, m, 0).toISOString().slice(0, 10); }
  function qs(o) { return Object.entries(o).map(([k, v]) => encodeURIComponent(k) + "=" + encodeURIComponent(Array.isArray(v) ? v.join(",") : v)).join("&"); }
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
  async function carga() {
    const f = filtros();
    const sel = document.getElementById("f-suc");
    if (sel.options.length) sel.options[0].textContent = window.__t("ui.todas");
    const r = await pide(["gastos_insumos", "gastos_servicios_basicos", "gastos_mantenimiento"]);
    const ks = r.kpis;
    window.__gastosStamp++;
    const corto = (window.I18N_DICT && window.I18N_DICT.resumen && window.I18N_DICT.resumen.corto) || {};
    [["gastos_insumos", ks.gastos_insumos], ["gastos_servicios_basicos", ks.gastos_servicios_basicos], ["gastos_mantenimiento", ks.gastos_mantenimiento]].forEach(([id, k]) => {
      const el = document.getElementById("kpi-" + id);
      UI.tarjetaKPI(el, { titulo: corto[id] || id, valor: k.value, unidad: k.unit, delta: k.delta_pct, estado: k.status, serie: k.trend });
      el.dataset.kpi = id;
      el.dataset.valor = k.value === null || k.value === undefined ? "" : String(k.value);
      el.appendChild(da(r.datos_al));
    });
    document.getElementById("sin-datos").hidden = !["gastos_insumos", "gastos_servicios_basicos", "gastos_mantenimiento"].every((id) => ks[id].value === null);
    aguaLuz(f, r.datos_al);
    proveedores(f, r.datos_al);
    presupuesto(f, r.datos_al);
  }
  async function aguaLuz(f, dal) {
    const el = document.getElementById("p-agua");
    const cuerpo = UI.panel(el, "Agua y luz por sucursal");
    const sels = f.suc.length ? f.suc : [1, 2, 3, 4, 5];
    const p = { ids: "gastos_servicios_basicos", desde: f.desde, hasta: f.hasta, por: "sucursal" };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const porMes = {};
    (r.kpis.gastos_servicios_basicos.desglose || []).forEach((d) => {
      porMes[d.mes] = porMes[d.mes] || {};
      porMes[d.mes][d.grupo] = (porMes[d.mes][d.grupo] || 0) + (d.valor || 0);
    });
    const meses = Object.keys(porMes).sort();
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    if (!meses.length) { cuerpo.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`; }
    else UI.grafico(g, {
      xAxis: { type: "category", data: meses },
      yAxis: {},
      series: sels.map((s) => ({ type: "line", name: "S" + s, data: meses.map((m) => (porMes[m][s] !== undefined ? porMes[m][s] : null)), connectNulls: false })),
    });
    el.appendChild(da(r.datos_al || dal));
  }
  async function proveedores(f, dal) {
    const el = document.getElementById("p-prov");
    const cuerpo = UI.panel(el, "Compras por proveedor y categoría");
    const p = { ids: "gastos_insumos", desde: f.desde, hasta: f.hasta, por: "proveedor" };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const tot = {};
    (r.kpis.gastos_insumos.desglose || []).forEach((d) => { tot[d.grupo] = (tot[d.grupo] || 0) + (d.valor || 0); });
    const top = Object.entries(tot).sort((a, b) => b[1] - a[1]).slice(0, 10);
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    if (!top.length) cuerpo.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.grafico(g, {
      yAxis: { type: "category", data: top.map((x) => String(x[0]).slice(0, 20)) },
      xAxis: {},
      series: [{ type: "bar", data: top.map((x) => Math.round(x[1] * 100) / 100) }],
    });
    el.appendChild(da(r.datos_al || dal));
  }
  async function presupuesto(f, dal) {
    const el = document.getElementById("p-pres");
    const cuerpo = UI.panel(el, "Real contra presupuesto");
    const p = { desde: f.desde.slice(0, 7), hasta: f.hasta.slice(0, 7) };
    const r = await (await fetch("/api/presupuesto/comparacion?" + qs(p))).json();
    if (!r.tiene_presupuesto) {
      cuerpo.innerHTML = `<p class="vacio">${window.__t("gastos.sube_presupuesto")}</p>`;
      el.appendChild(da(r.datos_al || dal));
      return;
    }
    const filas = r.filas.filter(() => true);
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    if (!filas.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.tabla(t, ["mes", "rubro", "real", "presupuesto", "desvio_pct", "estado"], filas);
    el.appendChild(da(r.datos_al || dal));
  }
  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("menu").addEventListener("click", () => document.getElementById("lateral").classList.toggle("cerrada"));
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    const sel = document.getElementById("f-suc");
    const todas = document.createElement("option");
    todas.value = "";
    todas.textContent = window.__t("ui.todas");
    sel.appendChild(todas);
    [1, 2, 3, 4, 5].forEach((s) => { const o = document.createElement("option"); o.value = String(s); o.textContent = "S" + s; sel.appendChild(o); });
    ["f-suc", "f-desde", "f-hasta"].forEach((id) => document.getElementById(id).addEventListener("change", carga));
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    carga();
  });
})();
