// Pantalla Gobierno: catalogo, linaje, accesos y retencion.
(function () {
  let catalogo = [];
  function muestra(p) {
    ["catalogo", "linaje", "accesos", "retencion"].forEach((x) => {
      document.getElementById(x).hidden = x !== p;
    });
    if (p === "accesos") accesos();
    if (p === "retencion") retencion();
  }
  async function inicio() {
    const r = await fetch("/api/catalog");
    if (!r.ok) return;
    catalogo = (await r.json()).tablas;
    const sel = document.getElementById("tabla");
    catalogo.forEach((t) => {
      const o = document.createElement("option");
      o.value = t.tabla;
      o.textContent = t.tabla;
      sel.appendChild(o);
    });
    pinta("");
    try {
      const s = await fetch("/api/status/test-data");
      if (s.ok && (await s.json()).test_data) document.getElementById("franja-prueba").hidden = false;
    } catch (e) { /* sin sesion */ }
  }
  function pinta(filtro) {
    const c = document.getElementById("catalogo");
    c.innerHTML = "";
    catalogo.forEach((t) => {
      const cols = t.columnas.filter((x) => !filtro || x.nombre.includes(filtro));
      if (filtro && !cols.length) return;
      const d = document.createElement("div");
      d.innerHTML = `<h3>${t.tabla} (${window.__t("gobierno.dueno")}: ${t.dueno}, ${window.__t("gobierno.max")}: ${t.max_clasificacion}, ${window.__t("gobierno.ret")} ${t.retencion_dias}d)</h3>` +
        `<p>${t.proposito} · ${window.__t("gobierno.ultima_carga")} ${t.ultima_carga || "—"} ${window.__t("gobierno.por")} ${t.quien_subio || "—"}</p>` +
        cols.map((x) => `<div>${x.nombre} · ${window.__t("gobierno.t_" + x.tipo) || x.tipo} · ${x.clasificacion}${x.pii ? " · pii" : ""}</div>`).join("");
      c.appendChild(d);
    });
  }
  async function linaje() {
    const t = document.getElementById("tabla").value;
    const r = await fetch("/api/lineage/" + t);
    if (!r.ok) return;
    const j = await r.json();
    document.getElementById("linaje-cuerpo").innerHTML =
      "<h3>" + window.__t("gobierno.cargas") + "</h3>" + j.cargas.map((x) => `<div>${x.fecha} · ${x.archivo} · ${x.usuario} · ${x.filas} ${window.__t("gobierno.filas")} · ${x.modo}</div>`).join("") +
      "<h3>" + window.__t("gobierno.reparaciones") + "</h3>" + (j.reparaciones.map((x) => `<div>${x.fecha}: ${x.reparadas}</div>`).join("") || "—");
  }
  async function accesos() {
    const r = await fetch("/api/governance/access-review");
    if (!r.ok) { document.getElementById("accesos-cuerpo").textContent = window.__t("gobierno.sin_permiso"); return; }
    const j = await r.json();
    document.getElementById("accesos-cuerpo").innerHTML = j.usuarios.map((u) =>
      `<div>${u.usuario} · ${u.rol} · ${window.__t("gobierno.suc")} ${u.sucursal_id} · ${window.__t("gobierno.ultimo")} ${u.ultimo_ingreso || window.__t("gobierno.nunca")}${u.inactivo_90d ? " · " + window.__t("gobierno.inactivo") + " 90d" : ""}</div>`).join("");
  }
  async function retencion() {
    const r = await fetch("/api/governance/retention");
    if (!r.ok) { document.getElementById("retencion-cuerpo").textContent = window.__t("gobierno.sin_permiso"); return; }
    const j = await r.json();
    document.getElementById("retencion-cuerpo").innerHTML =
      (j.pendientes.map((p) => `<div>${p.tipo} · ${p.tabla} · ${p.archivo} · ${p.fecha}</div>`).join("") || window.__t("gobierno.nada_vencido"));
  }
  document.addEventListener("DOMContentLoaded", () => {
    inicio();
    UI.contexto("gobierno");
    document.querySelectorAll("button[data-p]").forEach((b) => b.addEventListener("click", () => muestra(b.dataset.p)));
    document.getElementById("busca").addEventListener("input", (e) => pinta(e.target.value));
    document.getElementById("ver-linaje").addEventListener("click", linaje);
  });
})();
