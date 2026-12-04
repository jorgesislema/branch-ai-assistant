// Panel del auditor: hallazgos, seguimiento, muestreo y meses cerrados.
(function () {
  window.__audStamp = 0;
  async function carga() {
    const r = await (await fetch("/api/auditoria/hallazgos")).json();
    const c = await (await fetch("/api/auditoria/contadores")).json();
    document.getElementById("contadores").textContent =
      `alta ${c.contadores.alta || 0} · media ${c.contadores.media || 0} · baja ${c.contadores.baja || 0}`;
    window.__audStamp++;
    const f = document.getElementById("f-estado").value;
    const hs = r.hallazgos.filter((h) => !f || h.estado === f);
    const t = document.createElement("div");
    const cont = document.getElementById("tabla");
    cont.innerHTML = "";
    cont.appendChild(t);
    if (!hs.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.tabla(t, ["gravedad", "regla", "estado", "n", "resumen"], hs.map((h) => ({ gravedad: h.gravedad, regla: h.regla, estado: h.estado, n: h.n, resumen: h.resumen.slice(0, 90) })));
    const det = document.createElement("div");
    cont.appendChild(det);
    hs.slice(0, 5).forEach((h) => {
      const d = document.createElement("details");
      d.innerHTML = `<summary>${h.clave} — ${h.estado}</summary><pre>${JSON.stringify(h.filas.slice(0, 10), null, 1)}</pre>` +
        `<button data-id="${h.id}" data-a="rev">Marcar revisado</button> <button data-id="${h.id}" data-a="csv">Exportar hallazgos</button>`;
      det.appendChild(d);
    });
    det.querySelectorAll("button").forEach((b) => b.addEventListener("click", async () => {
      if (b.dataset.a === "rev") {
        const csrf = window.__csrf || "";
        await fetch(`/api/hallazgos/${b.dataset.id}/revision`, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: JSON.stringify({ nota: "revisado en panel" }) });
        carga();
      } else {
        window.location.href = "/api/auditoria/exportar";
      }
    }));
    const v = await (await fetch("/api/audit/verify")).json().catch(() => null);
    document.getElementById("bitacora").textContent = v ? (v.integra ? "Íntegra" : "Rota") : "—";
    muestra();
    periodos();
  }
  async function muestra() {
    const el = document.getElementById("p-muestra");
    const cuerpo = UI.panel(el, "Muestreo");
    cuerpo.innerHTML = `<input id="m-tabla" value="facturacion_clientes"> <input id="m-n" type="number" value="10"> <input id="m-sem" type="number" value="1"> <button id="m-go">Sacar muestra</button><div id="m-out"></div>`;
    cuerpo.querySelector("#m-go").addEventListener("click", async () => {
      const p = new URLSearchParams({ tabla: cuerpo.querySelector("#m-tabla").value, n: cuerpo.querySelector("#m-n").value, semilla: cuerpo.querySelector("#m-sem").value });
      const r = await (await fetch("/api/auditoria/muestra?" + p)).json();
      cuerpo.querySelector("#m-out").textContent = `semilla ${r.semilla}: ${r.n} filas`;
    });
  }
  async function periodos() {
    const el = document.getElementById("p-periodos");
    const cuerpo = UI.panel(el, "Meses cerrados");
    const r = await (await fetch("/api/periodos")).json();
    cuerpo.innerHTML = (r.cerrados || []).map((x) => `<div>${x.mes} · ${x.motivo || ""}</div>`).join("") || `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
  }
  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("menu").addEventListener("click", () => document.getElementById("lateral").classList.toggle("cerrada"));
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    fetch("/api/csrf").then((r) => r.json()).then((u) => { window.__csrf = u.csrf || ""; }).catch(() => {});
    document.getElementById("f-estado").addEventListener("change", carga);
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", carga);
    carga();
  });
})();
