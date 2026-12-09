// Tablero Mantenimiento y equipos: datos de /api/kpis y /api/equipos.
(function () {
  window.__mantStamp = 0;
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
    const r = await pide(["eventos_mantenimiento", "horas_parado", "mttr_horas", "mtbf_horas", "costo_mant_por_hora", "valor_libros", "equipos_fuera_vida_pct"]);
    const ks = r.kpis;
    window.__mantStamp++;
    ["eventos_mantenimiento", "horas_parado", "mttr_horas"].forEach((id) => tarjeta(id, ks[id], r.datos_al));
    window.__kpisVisibles = {};
    ["eventos_mantenimiento", "horas_parado", "mttr_horas", "mtbf_horas", "costo_mant_por_hora", "valor_libros", "equipos_fuera_vida_pct"].forEach((id) => { if (ks[id]) window.__kpisVisibles[id] = ks[id].value; });
    UI.contexto("mantenimiento");
    document.getElementById("sin-datos").hidden = !["eventos_mantenimiento", "horas_parado"].every((id) => ks[id].value === null);
    evMes(f, r.datos_al);
    calendario(r.datos_al);
    horasSuc(f, r.datos_al);
    costoTipo(f, r.datos_al);
    vidaUtil(r.datos_al);
    libros(ks, r.datos_al);
  }
  async function evMes(f, dal) {
    const el = document.getElementById("p-evmes");
    const cuerpo = UI.panel(el, window.__t("mantenimiento.ev_mes"));
    const p = { ids: "eventos_mantenimiento", desde: f.desde, hasta: f.hasta, por: "gravedad" };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const porMes = {};
    (r.kpis.eventos_mantenimiento.desglose || []).forEach((d) => {
      porMes[d.mes] = porMes[d.mes] || {};
      porMes[d.mes][d.grupo] = (porMes[d.mes][d.grupo] || 0) + (d.valor || 0);
    });
    const meses = Object.keys(porMes).sort();
    const gs = [...new Set((r.kpis.eventos_mantenimiento.desglose || []).map((d) => d.grupo))];
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    if (!meses.length) cuerpo.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.grafico(g, {
      xAxis: { type: "category", data: meses },
      yAxis: {},
      series: gs.map((s) => ({ type: "bar", stack: "t", name: s, data: meses.map((m) => porMes[m][s] || null) })),
    });
    el.appendChild(da(dal));
  }
  async function calendario(dal) {
    const el = document.getElementById("p-cal");
    const cuerpo = UI.panel(el, window.__t("mantenimiento.proximos"));
    const r = await (await fetch("/api/mantenimiento/proximos?dias=90")).json();
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    if (!r.proximos.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.tabla(t, ["fecha", "tipo", "sucursal", "en_dias", "banda"], r.proximos.slice(0, 50), ["fecha", "tipo", "sucursal", "en_dias", "banda"].map((k) => window.__t("mantenimiento.h_" + k)));
    el.appendChild(da(r.datos_al || dal));
  }
  async function horasSuc(f, dal) {
    const el = document.getElementById("p-horas");
    const cuerpo = UI.panel(el, window.__t("mantenimiento.horas_suc"));
    const sels = f.suc.length ? f.suc : [1, 2, 3, 4, 5];
    const vals = [];
    for (const s of sels) {
      const r = await (await fetch("/api/kpis?" + qs({ ids: "horas_parado", desde: f.desde, hasta: f.hasta, sucursales: String(s) }))).json();
      vals.push(r.kpis.horas_parado.value);
    }
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, { xAxis: { type: "category", data: sels.map((s) => "S" + s) }, yAxis: {}, series: [{ type: "bar", data: vals }] });
    el.appendChild(da(dal));
  }
  async function costoTipo(f, dal) {
    const el = document.getElementById("p-costo");
    const cuerpo = UI.panel(el, window.__t("mantenimiento.costo_tipo"));
    const p = { ids: "gastos_mantenimiento", desde: f.desde, hasta: f.hasta, por: "tipo" };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const tot = {};
    (r.kpis.gastos_mantenimiento.desglose || []).forEach((d) => { tot[d.grupo] = (tot[d.grupo] || 0) + (d.valor || 0); });
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    if (!Object.keys(tot).length) cuerpo.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.grafico(g, {
      yAxis: { type: "category", data: Object.keys(tot) },
      xAxis: {},
      series: [{ type: "bar", data: Object.values(tot).map((v) => Math.round(v * 100) / 100) }],
    });
    el.appendChild(da(r.datos_al || dal));
  }
  async function vidaUtil(dal) {
    const el = document.getElementById("p-vida");
    const cuerpo = UI.panel(el, window.__t("mantenimiento.vida"));
    const r = await (await fetch("/api/equipos/vida")).json();
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    if (!r.equipos.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else {
      const top = r.equipos.slice().sort((a, b) => a.restante - b.restante).slice(0, 30);
      const g = document.createElement("div");
      g.className = "grafico";
      cuerpo.appendChild(g);
      UI.grafico(g, {
        yAxis: { type: "category", data: top.map((x) => "E" + x.equipo) },
        xAxis: {},
        series: [{ type: "bar", data: top.map((x) => Math.max(0, x.restante)), itemStyle: { color: (p) => top[p.dataIndex].vencido ? "#b91c1c" : "#3a3a3f" } }],
      });
    }
    el.appendChild(da(r.datos_al || dal));
  }
  function libros(ks, dal) {
    const el = document.getElementById("p-libros");
    const cuerpo = UI.panel(el, window.__t("mantenimiento.libros"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    const v = ks.valor_libros;
    UI.grafico(g, {
      xAxis: { type: "category", data: v.trend.map((p) => p.mes) },
      yAxis: {},
      series: [{ type: "line", data: v.trend.map((p) => p.valor) }],
    });
    el.appendChild(da(dal));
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
    try { await window.__estadoListo; } catch (e) { /* sin estado */ }
    if (window.__estado) window.__estado.reaplica();
    ["f-suc", "f-desde", "f-hasta"].forEach((id) => document.getElementById(id).addEventListener("change", carga));
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    const t0 = document.getElementById("f-suc");
    const obs = () => {
      const o = [...t0.options].find((x) => x.value === "");
      if (o) o.textContent = window.__t("ui.todas");
    };
    obs();
    document.addEventListener("idioma", obs);
    carga();
  });
})();
