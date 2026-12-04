// Pantalla Alertas: campana, reglas editables e informes programados.
(function () {
  async function carga() {
    const r = await (await fetch("/api/alertas")).json().catch(() => ({ alertas: [], pendientes: 0 }));
    const el = document.getElementById("lista");
    const cuerpo = UI.panel(el, "Alertas (" + (r.pendientes || 0) + " pendientes)");
    cuerpo.innerHTML = (r.alertas || []).map((x) =>
      `<div class="alerta${x.vista ? "" : " roja"}">${x.periodo} · ${x.regla} · ${x.valor} (umbral ${x.umbral}) · suc ${x.sucursal || "—"}</div>`).join("") ||
      `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    reglas();
    programados();
  }
  async function reglas() {
    const el = document.getElementById("reglas");
    const cuerpo = UI.panel(el, "Reglas (kpi_rules.json)");
    const r = await (await fetch("/api/alertas/reglas")).json().catch(() => null);
    if (!r) { cuerpo.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`; return; }
    cuerpo.innerHTML = Object.entries(r.reglas).map(([id, x]) =>
      `<div><strong>${id}</strong>: ${x.kpi || x.medida} ${x.cond} ${x.umbral} · suc ${(x.sucursales || []).join(",")}<br><small>${x.porque || ""}</small></div>`).join("");
  }
  async function programados() {
    const el = document.getElementById("prog");
    const cuerpo = UI.panel(el, "Informes programados");
    const r = await (await fetch("/api/informes-programados")).json().catch(() => ({ programados: [] }));
    cuerpo.innerHTML = (r.programados || []).map((x) =>
      `<div>#${x.id} ${x.tipo} ${x.frecuencia} ${x.hora} · último ${x.ultimo || "—"}</div>`).join("") ||
      `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
  }
  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("menu").addEventListener("click", () => document.getElementById("lateral").classList.toggle("cerrada"));
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    carga();
  });
})();
