// Pantalla Calidad: tarjetas con semaforo y perfil por columna.
(function () {
  function color(nota) {
    return nota >= 90 ? "green" : nota >= 70 ? "orange" : "red";
  }
  async function carga() {
    const r = await fetch("/api/quality");
    if (!r.ok) return;
    const j = await r.json();
    const cont = document.getElementById("tarjetas");
    cont.innerHTML = "";
    Object.values(j.tablas).forEach((t) => {
      const d = document.createElement("div");
      d.className = "tarjeta";
      const partes = Object.entries(t.partes).map(([k, v]) =>
        `<div>${window.__t("calidad.p_" + k)}: <span style="display:inline-block;width:${v}%;background:${color(v)};height:8px"></span> ${v}</div>`).join("");
      d.innerHTML = `<h3>${t.tabla} — <span style="color:${color(t.nota)}">● ${t.nota}</span></h3>` +
        partes + `<p>${(t.problemas || []).join("; ")}</p>` +
        `<button data-tabla="${t.tabla}">${window.__t("calidad.ver_perfil")}</button>`;
      cont.appendChild(d);
    });
    cont.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => ver(b.dataset.tabla)));
    try {
      const s = await fetch("/api/status/test-data");
      if (s.ok && (await s.json()).test_data) document.getElementById("franja-prueba").hidden = false;
    } catch (e) { /* sin sesion */ }
  }
  async function ver(tabla) {
    const r = await fetch("/api/eda/" + tabla);
    if (!r.ok) return;
    const j = await r.json();
    document.getElementById("perfil").hidden = false;
    document.getElementById("perfil-titulo").textContent = tabla + " (" + j.filas + " " + window.__t("calidad.filas") + ")";
    const c = document.getElementById("perfil-cuerpo");
    c.innerHTML = "";
    j.columnas.forEach((col) => {
      const d = document.createElement("div");
      let extra = "";
      if (col.top) {
        const max = Math.max(...col.top.map((t) => t.n));
        extra = col.top.map((t) => `<div>${t.valor}: <span style="display:inline-block;width:${Math.round(100 * t.n / max)}px;background:gray;height:8px"></span> ${t.n}</div>`).join("");
      } else if (col.media !== undefined && col.media !== null) {
        extra = `<div>min ${col.min} · max ${col.max} · ${window.__t("calidad.media")} ${col.media} · ${window.__t("calidad.mediana")} ${col.mediana} · ${window.__t("calidad.atipicos")} ${(col.atipicos || []).length}</div>`;
      } else if (col.min !== undefined && col.min !== null) {
        extra = `<div>${col.min} … ${col.max}</div>`;
      }
      d.innerHTML = `<h4>${col.nombre} (${window.__t("gobierno.t_" + col.tipo) || col.tipo})</h4><div>${window.__t("calidad.nulos")} ${col.nulos} (${col.nulos_pct}%) · ${window.__t("calidad.unicos")} ${col.unicos}</div>` + extra;
      c.appendChild(d);
    });
  }
  document.addEventListener("DOMContentLoaded", carga);
  document.addEventListener("DOMContentLoaded", () => UI.contexto("calidad"));
})();
