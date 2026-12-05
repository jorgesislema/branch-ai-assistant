// Panel del auditor: hallazgos, seguimiento, muestreo y meses cerrados.
(function () {
  window.__audStamp = 0;
  async function carga() {
    const r = await (await fetch("/api/auditoria/hallazgos")).json();
    const c = await (await fetch("/api/auditoria/contadores")).json();
    document.getElementById("contadores").textContent =
      `${window.__t("auditoria.alta")} ${c.contadores.alta || 0} · ${window.__t("auditoria.media")} ${c.contadores.media || 0} · ${window.__t("auditoria.baja")} ${c.contadores.baja || 0}`;
    window.__audStamp++;
    const f = document.getElementById("f-estado").value;
    const EST = (window.I18N_DICT && window.I18N_DICT.auditoria && window.I18N_DICT.auditoria.estados) || {};
    const GRAV = { Alta: window.__t("auditoria.alta"), Media: window.__t("auditoria.media"), Baja: window.__t("auditoria.baja") };
    const hs = r.hallazgos.filter((h) => !f || h.estado === f);
    const muestra = hs.map((h) => ({ gravedad: GRAV[h.gravedad] || h.gravedad, regla: h.regla, estado: EST[h.estado] || h.estado, n: h.n, resumen: h.resumen.slice(0, 90) }));
    const t = document.createElement("div");
    const cont = document.getElementById("tabla");
    cont.innerHTML = "";
    cont.appendChild(t);
    if (!hs.length) t.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    else UI.tabla(t, ["gravedad", "regla", "estado", "n", "resumen"], muestra, ["gravedad", "regla", "estado", "n", "resumen"].map((k) => window.__t("auditoria.h_" + k)));
    const det = document.createElement("div");
    cont.appendChild(det);
    hs.slice(0, 5).forEach((h) => {
      const d = document.createElement("details");
      d.innerHTML = `<summary>${h.clave} — ${h.estado}</summary><pre>${JSON.stringify(h.filas.slice(0, 10), null, 1)}</pre>` +
        `<button data-id="${h.id}" data-a="rev">${window.__t("auditoria.revisado")}</button> <button data-id="${h.id}" data-a="csv">${window.__t("auditoria.exportar_h")}</button>`;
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
    document.getElementById("bitacora").textContent = v ? (v.integra ? window.__t("auditoria.integra") : window.__t("auditoria.rota")) : "—";
    muestra();
    periodos();
  }
  async function muestra() {
    const el = document.getElementById("p-muestra");
    const cuerpo = UI.panel(el, window.__t("auditoria.muestra"));
    cuerpo.innerHTML = `<input id="m-tabla" value="facturacion_clientes"> <input id="m-n" type="number" value="10"> <input id="m-sem" type="number" value="1"> <button id="m-go">${window.__t("auditoria.muestra")}</button><div id="m-out"></div>`;
    cuerpo.querySelector("#m-go").addEventListener("click", async () => {
      const p = new URLSearchParams({ tabla: cuerpo.querySelector("#m-tabla").value, n: cuerpo.querySelector("#m-n").value, semilla: cuerpo.querySelector("#m-sem").value });
      const r = await (await fetch("/api/auditoria/muestra?" + p)).json();
      cuerpo.querySelector("#m-out").textContent = `${window.__t("auditoria.semilla")} ${r.semilla}: ${r.n} ${window.__t("auditoria.filas")}`;
    });
  }
  async function periodos() {
    const el = document.getElementById("p-periodos");
    const cuerpo = UI.panel(el, window.__t("auditoria.meses"));
    const r = await (await fetch("/api/periodos")).json();
    cuerpo.innerHTML = (r.cerrados || []).map((x) => `<div>${x.mes} · ${x.motivo || ""}</div>`).join("") || `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
  }
  document.addEventListener("DOMContentLoaded", async () => {
    await (window.__listo || Promise.resolve());
    const sel = document.getElementById("f-estado");
    const EST = (window.I18N_DICT && window.I18N_DICT.auditoria && window.I18N_DICT.auditoria.estados) || {};
    [["", window.__t("auditoria.todos")], ["Abierto", "Abierto"], ["Plan de acción", "Plan de acción"], ["En curso", "En curso"], ["Cerrado", "Cerrado"], ["Verificado", "Verificado"]].forEach(([v, k]) => {
      const o = document.createElement("option");
      o.value = v;
      o.textContent = EST[k] || k;
      sel.appendChild(o);
    });
    const reetiq = () => { const D = (window.I18N_DICT && window.I18N_DICT.auditoria && window.I18N_DICT.auditoria.estados) || {}; Array.from(sel.options).forEach((o) => { o.textContent = o.value === "" ? window.__t("auditoria.todos") : (D[o.value] || o.value); }); };
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    fetch("/api/csrf").then((r) => r.json()).then((u) => { window.__csrf = u.csrf || ""; }).catch(() => {});
    document.getElementById("f-estado").addEventListener("change", carga);
    document.addEventListener("datos", carga);
    document.addEventListener("idioma", () => { reetiq(); carga(); });
    carga();
  });
})();
