// Pantalla Alertas: campana, reglas editables e informes programados.
(function () {
  function esc(v) {
    return String(v ?? "").replace(/[&<>"'`=]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "`": "&#96;", "=": "&#61;"}[c]));
  }
  async function carga() {
    const r = await (await fetch("/api/alertas")).json().catch(() => ({ alertas: [], pendientes: 0 }));
    const el = document.getElementById("lista");
    const cuerpo = UI.panel(el, window.__t("alertas.titulo") + " (" + (r.pendientes || 0) + " " + window.__t("alertas.pendientes") + ")");
    cuerpo.innerHTML = (r.alertas || []).map((x) =>
      `<div class="alerta${x.vista ? "" : " roja"}">${esc(x.periodo)} · ${esc(x.regla)} · ${esc(x.valor)} (${esc(window.__t("alertas.umbral"))} ${esc(x.umbral)}) · suc ${esc(x.sucursal || "—")}</div>`).join("") ||
      `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    reglas();
    programados();
    UI.contexto("alertas");
  }
  async function reglas() {
    const el = document.getElementById("reglas");
    const cuerpo = UI.panel(el, window.__t("alertas.reglas") + " (kpi_rules.json)");
    const r = await (await fetch("/api/alertas/reglas")).json().catch(() => null);
    if (!r) { cuerpo.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`; return; }
    cuerpo.innerHTML = Object.entries(r.reglas).map(([id, x]) =>
      `<div><strong>${esc(id)}</strong>: ${esc(x.kpi || x.medida)} ${esc(x.cond)} ${esc(x.umbral)} · suc ${esc((x.sucursales || []).join(","))}<br><small>${esc(x.porque || "")}</small></div>`).join("");
  }
  async function programados() {
    const el = document.getElementById("prog");
    const cuerpo = UI.panel(el, window.__t("alertas.prog"));
    const r = await (await fetch("/api/informes-programados")).json().catch(() => ({ programados: [] }));
    cuerpo.innerHTML = (r.programados || []).map((x) =>
      `<div>#${Number(x.id)} ${esc(x.tipo)} ${esc(x.frecuencia)} ${esc(x.hora)} · ${esc(window.__t("alertas.ultimo"))} ${esc(x.ultimo || "—")}</div>`).join("") ||
      `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
  }
  document.addEventListener("DOMContentLoaded", async () => {
    await (window.__listo || Promise.resolve());
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    carga();
  });
})();
