// Tablero Ventas y cobranza: datos de /api/kpis, sin sumar filas en el navegador.
(function () {
  window.__ventasStamp = 0;
  function filtros() {
    const s = document.getElementById("f-suc").value;
    return { suc: s ? [Number(s)] : [], desde: document.getElementById("f-desde").value + "-01", hasta: finMes(document.getElementById("f-hasta").value) };
  }
  function finMes(mm) { if (!/^\d{4}-\d{2}$/.test(mm || "")) return ""; const [y, m] = mm.split("-").map(Number); try { return new Date(y, m, 0).toISOString().slice(0, 10); } catch (e) { return ""; } }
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
  function novela(id, k, dal) {
    const corto = (window.I18N_DICT && window.I18N_DICT.resumen && window.I18N_DICT.resumen.corto) || {};
    const el = document.getElementById("kpi-" + id);
    UI.tarjetaKPI(el, { titulo: corto[id] || id, valor: k.value, unidad: k.unit, delta: k.delta_pct, mejorSi: (window.__MEJORSI || {})[id], estado: k.status, serie: k.trend, avisos: (k.alertas || []).map((a) => a[document.documentElement.lang === "en" ? "en" : "es"]), pie: window.__t("resumen.datos_al") + " " + (dal || "") });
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
    const r = await pide(["ingresos_subtotal", "facturas_emitidas", "facturas_pagadas", "facturas_vencidas", "ticket_promedio", "dias_cobro_promedio", "tasa_cobro_pct", "cuentas_por_cobrar_total"]);
    const ks = r.kpis;
    window.__ventasStamp++;
    window.__kpisVisibles = {};
    ["ingresos_subtotal", "facturas_emitidas", "facturas_pagadas", "facturas_vencidas", "ticket_promedio", "dias_cobro_promedio", "tasa_cobro_pct", "cuentas_por_cobrar_total"].forEach((id) => { if (ks[id]) window.__kpisVisibles[id] = ks[id].value; });
    ["facturas_emitidas", "ticket_promedio", "dias_cobro_promedio"].forEach((id) => novela(id, ks[id], r.datos_al));
    UI.contexto("ventas");
    document.getElementById("sin-datos").hidden = !["ingresos_subtotal", "facturas_emitidas"].every((id) => ks[id].value === null);
    ingServicio(f, r.datos_al);
    embudo(ks, r.datos_al);
    aging(ks, r.datos_al);
    topClientes(f, r.datos_al);
    diasSucursal(f, r.datos_al);
    vencidas(f, r.datos_al);
  }
  async function ingServicio(f, dal) {
    const el = document.getElementById("p-ing");
    const cuerpo = UI.panel(el, window.__t("ventas.ing_servicio"));
    const p = { ids: "ingresos_subtotal", desde: f.desde, hasta: f.hasta, por: "servicio" };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const porMes = {};
    (r.kpis.ingresos_subtotal.desglose || []).forEach((d) => {
      porMes[d.mes] = porMes[d.mes] || {};
      porMes[d.mes][d.grupo] = (porMes[d.mes][d.grupo] || 0) + (d.valor || 0);
    });
    const meses = Object.keys(porMes).sort();
    const servs = [...new Set((r.kpis.ingresos_subtotal.desglose || []).map((d) => d.grupo))];
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    const mesesVacios = meses.filter((m) => servs.every((s) => !(porMes[m][s] > 0)));
    UI.grafico(g, {
      xAxis: { type: "category", data: meses.length ? meses : ["—"] },
      yAxis: {},
      series: meses.length ? servs.map((s) => ({ type: "bar", stack: "t", name: "S" + s, data: meses.map((m) => porMes[m][s] || null) })) : [{ type: "bar", data: [] }],
      graphic: mesesVacios.length === meses.length && meses.length ? [{ type: "text", left: "center", top: "middle", style: { text: window.__t("ui.sin_datos") } }] : [],
    });
    el.appendChild(da((r.datos_al || dal)));
  }
  function embudo(ks, dal) {
    const el = document.getElementById("p-embudo");
    const cuerpo = UI.panel(el, window.__t("ventas.embudo"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    const e = ks.facturas_emitidas.value || 0, p = ks.facturas_pagadas.value || 0, v = ks.facturas_vencidas.value || 0;
    UI.grafico(g, { series: [{ type: "funnel", data: [{ value: e, name: window.__t("ventas.emitidas") }, { value: p, name: window.__t("ventas.pagadas") }, { value: v, name: window.__t("ventas.vencidas") }] }] });
    el.appendChild(da(dal));
  }
  function aging(ks, dal) {
    const el = document.getElementById("p-aging");
    const cuerpo = UI.panel(el, window.__t("ventas.aging"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    const d = ks.cuentas_por_cobrar_total.detalle || { b0_30: 0, b31_60: 0, b61_90: 0, b90: 0 };
    UI.grafico(g, {
      xAxis: { type: "category", data: ["0-30", "31-60", "61-90", "+90"] },
      yAxis: {},
      series: [{ type: "bar", stack: "c", data: [d.b0_30, d.b31_60, d.b61_90, d.b90] }],
    });
    el.appendChild(da(dal));
  }
  async function topClientes(f, dal) {
    const el = document.getElementById("p-top");
    const cuerpo = UI.panel(el, window.__t("ventas.top"));
    const p = { ids: "ingresos_subtotal", desde: f.desde, hasta: f.hasta, por: "cliente" };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const tot = {};
    (r.kpis.ingresos_subtotal.desglose || []).forEach((d) => { tot[d.grupo] = (tot[d.grupo] || 0) + (d.valor || 0); });
    const top = Object.entries(tot).sort((a, b) => b[1] - a[1]).slice(0, 10);
    const suma = top.reduce((a, x) => a + x[1], 0);
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      yAxis: { type: "category", data: top.map((x) => String(x[0]).slice(0, 18)) },
      xAxis: {},
      series: [{ type: "bar", data: top.map((x) => Math.round(x[1] * 100) / 100) }],
    });
    const pc = document.createElement("div");
    const ing = top.reduce((a, x) => a + x[1], 0);
    pc.textContent = suma ? window.__t("ventas.top10") + ": " + UI.formato(ing, "USD") : window.__t("ui.sin_datos");
    cuerpo.appendChild(pc);
    el.appendChild(da(r.datos_al || dal));
  }
  async function diasSucursal(f, dal) {
    const el = document.getElementById("p-dias");
    const cuerpo = UI.panel(el, window.__t("ventas.dias_suc"));
    const sels = f.suc.length ? f.suc : [1, 2, 3, 4, 5];
    const vals = [];
    for (const s of sels) {
      const r = await (await fetch("/api/kpis?" + qs({ ids: "dias_cobro_promedio", desde: f.desde, hasta: f.hasta, sucursales: String(s) }))).json();
      vals.push(r.kpis.dias_cobro_promedio.value);
    }
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      xAxis: { type: "category", data: sels.map((s) => "S" + s) },
      yAxis: {},
      series: [{ type: "bar", data: vals }],
    });
    el.appendChild(da(dal));
  }
  async function vencidas(f, dal) {
    const el = document.getElementById("p-venc");
    const cuerpo = UI.panel(el, window.__t("ventas.vencidas_t"));
    const p = { hasta: f.hasta };
    const r = await (await fetch("/api/cartera/vencidas?" + qs(p))).json();
    const filas = (r.vencidas || []).filter((x) => !f.suc.length || f.suc.includes(x.sucursal));
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    if (!filas.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.tabla(t, ["factura", "cliente", "sucursal", "vence", "dias_mora", "total"], filas, ["factura", "cliente", "sucursal", "vence", "dias_mora", "total"].map((k) => window.__t("ventas.h_" + k)));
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
      todas.textContent = window.__t("ui.todas");
      sel.appendChild(todas);
      [1, 2, 3, 4, 5].forEach((s) => { const o = document.createElement("option"); o.value = String(s); o.textContent = "S" + s; sel.appendChild(o); });
    }
    try { await window.__estadoListo; } catch (e) { /* sin estado */ }
    if (window.__estado) window.__estado.reaplica();
    ["f-suc", "f-desde", "f-hasta"].forEach((id) => document.getElementById(id).addEventListener("change", carga));
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    carga();
  });
})();
