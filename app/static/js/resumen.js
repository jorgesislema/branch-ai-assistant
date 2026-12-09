// Tablero resumen ejecutivo: 6 tarjetas, ingresos vs gastos, mapa sucursal x mes,
// ranking, donut de gastos, alertas y "lo que cambio" con reglas fijas.
(function () {
  const SEIS = ["ingresos_subtotal", "gastos_totales", "utilidad_operativa", "margen_operativo_pct", "disponibilidad_pct", "satisfaccion_promedio"];
  const GASTOS = ["gastos_servicios_basicos", "gastos_mantenimiento", "gastos_insumos", "gastos_nomina", "compensaciones_clientes"];
  let defs = {};
  let ultimos = {};
  window.__resumenStamp = 0;

  function filtros() {
    const s = document.getElementById("f-suc").value;
    return {
      suc: s ? [Number(s)] : [],
      desde: document.getElementById("f-desde").value + "-01",
      hasta: finMes(document.getElementById("f-hasta").value),
    };
  }
  function finMes(mm) {
    if (!/^\d{4}-\d{2}$/.test(mm || "")) return "";
    const [y, m] = mm.split("-").map(Number);
    try {
      return new Date(y, m, 0).toISOString().slice(0, 10);
    } catch (e) { return ""; }
  }
  function qs(o) {
    return Object.entries(o).map(([k, v]) => encodeURIComponent(k) + "=" + encodeURIComponent(Array.isArray(v) ? v.join(",") : v)).join("&");
  }
  async function pide(ids, extra) {
    const f = filtros();
    const p = { ids: ids.join(","), desde: f.desde, hasta: f.hasta };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    Object.assign(p, extra || {});
    const r = await fetch("/api/kpis?" + qs(p));
    if (!r.ok) throw new Error("kpis");
    return r.json();
  }
  function pieDatos() { return (document.getElementById("f-comp").checked); }

  async function carga() {
    const _fd = document.getElementById("f-desde"), _fh = document.getElementById("f-hasta");
    if (!_fd || !_fd.value || !_fh || !_fh.value) return;
    const f = filtros();
    const sel0 = document.getElementById("f-suc");
    if (sel0.options.length) {
      const t0 = [...sel0.options].find((o) => o.value === "");
      if (t0) t0.textContent = window.__t("ui.todas");
    }
    const r = await pide(SEIS.concat(GASTOS));
    const ks = r.kpis;
    window.__resumenStamp++;
    const sello = {};
    SEIS.forEach((id) => {
      const k = ks[id];
      const d = (defs[id] || {});
      const el = document.getElementById("kpi-" + id);
      UI.tarjetaKPI(el, { titulo: nom(id), valor: k.value, unidad: k.unit, delta: pieDatos() ? k.delta_pct : null, mejorSi: (defs[id] || {}).mejor_si, estado: k.status, serie: k.trend, avisos: (k.alertas || []).map((a) => a[document.documentElement.lang === "en" ? "en" : "es"]), pie: window.__t("resumen.datos_al") + " " + (r.datos_al || "") });
      el.dataset.kpi = id;
      el.dataset.valor = k.value === null ? "" : String(k.value);
      sello[id] = k.value;
    });
    ultimos = sello;
    window.__kpisVisibles = sello;
    UI.contexto("resumen");
    document.getElementById("sin-datos").hidden = !SEIS.every((id) => ks[id].value === null);
    barras(ks, r.datos_al);
    mapa(f);
    ranking(f);
    dona(ks, r.datos_al);
    alertas(ks, r.datos_al);
    cambio(ks, r.datos_al);
  }
  function nom(id) {
    const d = defs[id] || {};
    const corto = (window.I18N_DICT && window.I18N_DICT.resumen && window.I18N_DICT.resumen.corto) || {};
    if (corto[id]) return corto[id];
    return (document.documentElement.lang === "en" ? d.en : d.es) || d.es || id;
  }
  function barras(ks, dal) {
    const el = document.getElementById("p-inge");
    const cuerpo = UI.panel(el, window.__t("resumen.ing_vs_gas"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    const t = ks.ingresos_subtotal.trend;
    UI.grafico(g, {
      xAxis: { type: "category", data: t.map((p) => p.mes), axisLabel: { formatter: (v) => window.Formato ? window.Formato.mesCorto(v) : v } },
      yAxis: {},
      tooltip: { valueFormatter: (v) => window.Formato ? window.Formato.moneda(v) : v },
      series: [
        { type: "bar", name: window.__t("resumen.ing"), data: t.map((p) => p.valor) },
        { type: "bar", name: window.__t("resumen.gas"), data: ks.gastos_totales.trend.map((p) => p.valor) },
        // Los meses sin dato quedan como null y se ven como hueco, nunca como 0.
        { type: "line", name: window.__t("resumen.util"), data: ks.utilidad_operativa.trend.map((p) => p.valor), connectNulls: false },
      ],
    });
    el.appendChild(da(dal));
  }
  function da(dal) {
    const d = document.createElement("div");
    d.className = "datos-al";
    d.textContent = window.__t("resumen.datos_al") + " " + (dal || "");
    return d;
  }
  async function mapa(f) {
    const el = document.getElementById("p-mapa");
    const cuerpo = UI.panel(el, window.__t("resumen.margen_suc_mes"));
    const sels = f.suc.length ? f.suc : [1, 2, 3, 4, 5];
    const filas = [];
    const meses = [];
    for (const s of sels) {
      const r = await (await fetch("/api/kpis?" + qs({ ids: "margen_operativo_pct", desde: f.desde, hasta: f.hasta, sucursales: String(s) }))).json();
      r.kpis.margen_operativo_pct.trend.forEach((p) => {
        if (!meses.includes(p.mes)) meses.push(p.mes);
      });
      r.kpis.margen_operativo_pct.trend.forEach((p) => {
        filas.push([p.mes, s, p.valor === null ? "-" : p.valor]);
      });
    }
    meses.sort();
    const idx = {};
    meses.forEach((m, i) => { idx[m] = i; });
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    const inst = UI.grafico(g, {
      xAxis: { type: "category", data: meses },
      yAxis: { type: "category", data: sels.map((x) => "S" + x) },
      visualMap: { min: -50, max: 100, calculable: true },
      series: [{ type: "heatmap", data: filas.map((f3) => [idx[f3[0]], sels.indexOf(f3[1]), f3[2]]), label: { show: false } }],
    });
    if (inst) inst.on("click", (p) => {
      const s = sels[p.value[1]];
      if (s) {
        document.getElementById("f-suc").value = String(s);
        UI.emitFiltro("sucursal", s);
        carga();
      }
    });
    el.appendChild(da(""));
  }
  async function ranking(f) {
    const el = document.getElementById("p-rank");
    const cuerpo = UI.panel(el, window.__t("resumen.ranking"));
    const p = { ids: "ingresos_subtotal", desde: f.desde, hasta: f.hasta, por: "sucursal" };
    if (f.suc.length) p.sucursales = f.suc.join(",");
    const r = await (await fetch("/api/kpis?" + qs(p))).json();
    const por = {};
    (r.kpis.ingresos_subtotal.desglose || []).forEach((d) => { por[d.grupo] = (por[d.grupo] || 0) + (d.valor || 0); });
    const orden = Object.entries(por).sort((a, b) => b[1] - a[1]);
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      yAxis: { type: "category", data: orden.map((x) => "S" + x[0]) },
      xAxis: {},
      series: [{ type: "bar", data: orden.map((x) => Math.round(x[1] * 100) / 100) }],
    });
    el.appendChild(da(r.datos_al));
  }
  function dona(ks, dal) {
    const el = document.getElementById("p-gastos");
    const cuerpo = UI.panel(el, window.__t("resumen.gastos_tipo"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      series: [{ type: "pie", radius: ["40%", "70%"], data: GASTOS.map((id) => ({ name: nom(id), value: ks[id] ? ks[id].value || 0 : 0 })) }],
    });
    el.appendChild(da(dal));
  }
  function alertas(ks, dal) {
    const el = document.getElementById("p-alert");
    const cuerpo = UI.panel(el, window.__t("resumen.alertas"));
    const items = [];
    Object.entries(ks).forEach(([id, k]) => {
      if (k.status === "rojo" || k.status === "amarillo") items.push({ t: `${nom(id)}: ${UI.formato(k.value, k.unit)}`, e: k.status });
      (k.alertas || []).forEach((a) => items.push({ t: a[document.documentElement.lang === "en" ? "en" : "es"], e: "amarillo" }));
    });
    cuerpo.innerHTML = items.length
      ? items.map((x) => `<div class="alerta${x.e === "rojo" ? " roja" : ""}">${x.e === "rojo" ? "■" : "▲"} ${x.t}</div>`).join("")
      : `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    el.appendChild(da(dal));
  }
  function cambio(ks, dal) {
    const el = document.getElementById("p-cambio");
    const cuerpo = UI.panel(el, window.__t("resumen.cambio"));
    const conDelta = SEIS.map((id) => ({ id, d: ks[id].delta_pct })).filter((x) => x.d !== null && x.d !== undefined);
    conDelta.sort((a, b) => Math.abs(b.d) - Math.abs(a.d));
    const uno = document.getElementById("f-desde").value === document.getElementById("f-hasta").value;
    const frases = conDelta.slice(0, 3).map((x) => {
      const v = Math.abs(x.d);
      const sube = x.d >= 0;
      const base = document.documentElement.lang === "en"
        ? `${nom(x.id)} ${sube ? "rose" : "fell"} ${v}% vs ${uno ? "last month" : "previous period"}`
        : `${nom(x.id)} ${sube ? "subieron" : "bajaron"} ${String(v).replace(".", ",")}% frente al ${uno ? "mes anterior" : "periodo anterior"}`;
      return `<p>${sube ? "▲" : "▼"} ${base}.</p>`;
    });
    cuerpo.innerHTML = frases.join("") || `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    el.appendChild(da(dal));
  }
  async function defsCarga() {
    try {
      const r = await fetch("/api/kpis/definitions");
      if (r.ok) {
        const j = await r.json();
        defs = {};
        j.definiciones.forEach((d) => { defs[d.id] = d; });
      }
    } catch (e) { /* sin sesion */ }
  }
  document.addEventListener("DOMContentLoaded", async () => {
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    UI.paleta([{ t: "Resumen", url: "/resumen" }, { t: "Cargar", url: "/cargar" }, { t: "Calidad", url: "/calidad" }, { t: "Gobierno", url: "/gobierno" }]);
    ["f-suc", "f-desde", "f-hasta", "f-comp"].forEach((id) => document.getElementById(id).addEventListener("change", carga));
    document.addEventListener("datos", () => {
      carga();
      document.querySelectorAll("[id^=kpi-]").forEach((el) => {
        el.style.transition = "background 0.6s";
        el.style.background = "var(--superficie-2)";
        setTimeout(() => { el.style.background = ""; }, 700);
      });
    });
    document.addEventListener("idioma", carga);
    await defsCarga();
    const sel = document.getElementById("f-suc");
    if (!sel.options.length) {
      const todas = document.createElement("option");
      todas.value = "";
      todas.textContent = window.__t("ui.todas");
      sel.appendChild(todas);
      [1, 2, 3, 4, 5].forEach((s) => {
        const o = document.createElement("option");
        o.value = String(s);
        o.textContent = "S" + s;
        sel.appendChild(o);
      });
    } else {
      const t0 = [...sel.options].find((o) => o.value === "");
      if (t0) t0.textContent = window.__t("ui.todas");
    }
    try { await window.__estadoListo; } catch (e) { /* sin estado */ }
    if (window.__estado) window.__estado.reaplica();
    carga();
  });
})();
