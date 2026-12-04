// Tablero Personal: distribucion, ausentismo, tardanzas, extra, licencias, antiguedad.
(function () {
  window.__personalStamp = 0;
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
    const r = await pide(["empleados_activos", "ausentismo_pct", "puntualidad_pct", "horas_extra", "costo_hora_extra", "tardanzas"]);
    const ks = r.kpis;
    window.__personalStamp++;
    ["empleados_activos", "ausentismo_pct", "puntualidad_pct"].forEach((id) => tarjeta(id, ks[id], r.datos_al));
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
    const cuerpo = UI.panel(el, "Activos por sucursal y departamento");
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
    const cuerpo = UI.panel(el, "Pirámide por cargo");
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
    const cuerpo = UI.panel(el, "Ausentismo y tardanzas");
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      xAxis: { type: "category", data: ks.ausentismo_pct.trend.map((p) => p.mes) },
      yAxis: {},
      series: [
        { type: "bar", name: "aus", data: ks.ausentismo_pct.trend.map((p) => p.valor) },
      ],
    });
    el.appendChild(da(dal));
  }
  function extraCosto(ks, dal) {
    const el = document.getElementById("p-extra");
    const cuerpo = UI.panel(el, "Horas extra y costo");
    const g = document.createElement("div");
    g.className = "grafico";
    cuerpo.appendChild(g);
    UI.grafico(g, {
      xAxis: { type: "category", data: ks.horas_extra.trend.map((p) => p.mes) },
      yAxis: {},
      series: [
        { type: "bar", name: "horas", data: ks.horas_extra.trend.map((p) => p.valor) },
        { type: "line", name: "costo", data: ks.costo_hora_extra.trend.map((p) => p.valor) },
      ],
    });
    el.appendChild(da(dal));
  }
  async function licencias(f, dal) {
    const el = document.getElementById("p-lic");
    const cuerpo = UI.panel(el, "Licencias en curso");
    const r = await (await fetch("/api/personal/licencias?" + qs({ desde: f.desde, hasta: f.hasta }))).json();
    const t = document.createElement("div");
    cuerpo.appendChild(t);
    if (!r.licencias.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.tabla(t, ["fecha", "tipo", "estado", "sucursal"], r.licencias.slice(0, 100));
    el.appendChild(da(r.datos_al || dal));
  }
  async function antiguedad(dal) {
    const el = document.getElementById("p-ant");
    const cuerpo = UI.panel(el, "Antigüedad");
    const r = await (await fetch("/api/personal/distribucion")).json();
    const d = document.createElement("div");
    d.innerHTML = `<p>Promedio: ${r.antiguedad_promedio_anos === null ? "—" : r.antiguedad_promedio_anos + " años"}</p>`;
    cuerpo.appendChild(d);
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
    const obs = () => { if (sel.options.length) sel.options[0].textContent = window.__t("ui.todas"); };
    obs();
    document.addEventListener("idioma", () => { obs(); carga(); });
    carga();
  });
})();
