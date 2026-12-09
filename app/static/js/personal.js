// Tablero Personal: distribucion, ausentismo, tardanzas, extra, licencias, antiguedad.
(function () {
  window.__personalStamp = 0;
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
    const r = await pide(["empleados_activos", "ausentismo_pct", "puntualidad_pct", "horas_extra", "costo_hora_extra", "tardanzas"]);
    const ks = r.kpis;
    window.__personalStamp++;
    ["empleados_activos", "ausentismo_pct", "puntualidad_pct"].forEach((id) => tarjeta(id, ks[id], r.datos_al));
    window.__kpisVisibles = {};
    ["empleados_activos", "ausentismo_pct", "puntualidad_pct", "horas_extra", "costo_hora_extra", "tardanzas"].forEach((id) => { if (ks[id]) window.__kpisVisibles[id] = ks[id].value; });
    UI.contexto("personal");
    document.getElementById("sin-datos").hidden = !["empleados_activos"].every((id) => ks[id].value === null);
    distribucion(r.datos_al);
    cargos(r.datos_al);
    ausTardanzas(ks, r.datos_al);
    extraCosto(ks, r.datos_al);
    licencias(f, r.datos_al);
    antiguedad(r.datos_al);
  }
  async function distribucion(dal) {
    const el = document.getElementById("p-dist");
    const cuerpo = UI.panel(el, window.__t("personal.activos"));
    const r = await (await fetch("/api/personal/distribucion")).json();
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      yAxis: { type: "category", data: Object.keys(r.por_sucursal).map((s) => "S" + s) },
      xAxis: {},
      series: [{ type: "bar", data: Object.values(r.por_sucursal) }],
    });
    el.appendChild(da(r.datos_al || dal));
  }
  async function cargos(dal) {
    const el = document.getElementById("p-cargo");
    const cuerpo = UI.panel(el, window.__t("personal.piramide"));
    const r = await (await fetch("/api/personal/distribucion")).json();
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      yAxis: { type: "category", data: Object.keys(r.por_cargo) },
      xAxis: {},
      series: [{ type: "bar", data: Object.values(r.por_cargo) }],
    });
    el.appendChild(da(r.datos_al || dal));
  }
  function ausTardanzas(ks, dal) {
    const el = document.getElementById("p-aus");
    const cuerpo = UI.panel(el, window.__t("personal.aus"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      xAxis: { type: "category", data: ks.ausentismo_pct.trend.map((p) => p.mes) },
      yAxis: {},
      series: [
        { type: "bar", name: window.__t("personal.aus_s"), data: ks.ausentismo_pct.trend.map((p) => p.valor) },
      ],
    });
    el.appendChild(da(dal));
  }
  function extraCosto(ks, dal) {
    const el = document.getElementById("p-extra");
    const cuerpo = UI.panel(el, window.__t("personal.extra"));
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      xAxis: { type: "category", data: ks.horas_extra.trend.map((p) => p.mes) },
      yAxis: {},
      series: [
        { type: "bar", name: window.__t("personal.horas_s"), data: ks.horas_extra.trend.map((p) => p.valor) },
        { type: "line", name: window.__t("personal.costo_s"), data: ks.costo_hora_extra.trend.map((p) => p.valor) },
      ],
    });
    el.appendChild(da(dal));
  }
  async function licencias(f, dal) {
    const el = document.getElementById("p-lic");
    const cuerpo = UI.panel(el, window.__t("personal.licencias"));
    const r = await (await fetch("/api/personal/licencias?" + qs({ desde: f.desde, hasta: f.hasta }))).json();
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    if (!r.licencias.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.tabla(t, ["fecha", "tipo", "estado", "sucursal"], r.licencias.slice(0, 100), ["fecha", "tipo", "estado", "sucursal"].map((k) => window.__t("personal.h_" + k)));
    el.appendChild(da(r.datos_al || dal));
  }
  async function antiguedad(dal) {
    const el = document.getElementById("p-ant");
    const cuerpo = UI.panel(el, window.__t("personal.antig"));
    const r = await (await fetch("/api/personal/distribucion")).json();
    const d = document.createElement("div");
    d.innerHTML = `<p>${window.__t("personal.promedio")}: ${r.antiguedad_promedio_anos === null ? "—" : r.antiguedad_promedio_anos + " " + window.__t("personal.anos")}</p>`;
    cuerpo.appendChild(d);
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
    try { await window.__estadoListo; } catch (e) { /* sin estado */ }
    if (window.__estado) window.__estado.reaplica();
    ["f-suc", "f-desde", "f-hasta"].forEach((id) => document.getElementById(id).addEventListener("change", carga));
    document.addEventListener("datos", carga);
    const obs = () => {
      const o = [...sel.options].find((x) => x.value === "");
      if (o) o.textContent = window.__t("ui.todas");
    };
    obs();
    document.addEventListener("idioma", () => { obs(); carga(); });
    carga();
  });
})();
