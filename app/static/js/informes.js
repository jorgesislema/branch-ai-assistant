// Pantalla Informes: lista, editor con vista previa, regenerar y aprobar.
(function () {
  let actual = null;
  let csrf = "";
  function esc(v) {
    return String(v ?? "").replace(/[&<>"'`=]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "`": "&#96;", "=": "&#61;"}[c]));
  }
  async function lista() {
    const r = await (await fetch("/api/informes")).json().catch(() => ({ informes: [] }));
    const el = document.getElementById("lista");
    const cuerpo = UI.panel(el, window.__t("informes.titulo"));
    cuerpo.innerHTML = (r.informes || []).map((x) =>
      `<div><button data-id="${Number(x.id)}">${esc(x.title)} (${esc(x.status)})</button></div>`).join("") ||
      `<p class="vacio">${window.__t("ui.sin_datos")}</p>`;
    cuerpo.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => ver(Number(b.dataset.id))));
  }
  async function ver(id) {
    const r = await (await fetch(`/api/informes/${id}`)).json();
    actual = r;
    document.getElementById("editor").hidden = false;
    document.getElementById("ed-titulo").textContent = r.title;
    document.getElementById("ed-estado").textContent = r.status;
    document.getElementById("ed-sha").textContent = (r.hechos_sha || "").slice(0, 12);
    document.getElementById("ed-texto").value = r.texto || "";
    document.getElementById("ed-vista").textContent = (r.texto || "").slice(0, 2000);
    document.getElementById("b-exportar").href = `/api/informes/${id}/exportar`;
  }
  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("menu").addEventListener("click", () => document.getElementById("lateral").classList.toggle("cerrada"));
    UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
    UI.franja();
    fetch("/api/csrf").then((r) => r.json()).then((j) => { csrf = j.csrf || ""; }).catch(() => {});
    document.getElementById("b-guardar").addEventListener("click", async () => {
      if (!actual) return;
      await fetch(`/api/informes/${actual.id}`, { method: "PUT", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: JSON.stringify({ texto: document.getElementById("ed-texto").value }) });
      ver(actual.id);
    });
    document.getElementById("b-regenerar").addEventListener("click", async () => {
      if (!actual) return;
      const r = await fetch(`/api/informes/${actual.id}/regenerar`, { method: "POST", headers: { "X-CSRF-Token": csrf } });
      if (r.ok) ver(actual.id); else UI.toast("Error");
    });
    document.getElementById("b-aprobar").addEventListener("click", async () => {
      if (!actual) return;
      const r = await fetch(`/api/informes/${actual.id}/aprobar`, { method: "POST", headers: { "X-CSRF-Token": csrf } });
      if (r.ok) { lista(); ver(actual.id); } else UI.toast("No tienes permiso");
    });
    document.getElementById("b-powerbi").addEventListener("click", async () => {
      const r = await fetch("/api/export/powerbi", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: JSON.stringify({ formato: "csv" }) });
      const j = await r.json().catch(() => ({}));
      UI.toast(r.ok ? window.__t("informes.powerbi_ok") : (j.detail || "Error"));
    });
    document.getElementById("b-enviar").addEventListener("click", async () => {      if (!actual) return;
      const dest = prompt("Destinatarios separados por coma:");
      if (!dest) return;
      const lista = dest.split(",").map((x) => x.trim()).filter(Boolean);
      const r = await fetch(`/api/informes/${actual.id}/enviar/vista-previa`, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: JSON.stringify({ destinatarios: lista }) });
      const j = await r.json();
      const d = document.getElementById("envio");
      d.hidden = false;
      if (!r.ok) { d.textContent = j.detail || "Error"; return; }
      d.innerHTML = `<div class="panel"><h3>Confirmar envío</h3>` +
        `<p>Para: ${esc((j.destinatarios || []).join(", ")) || "—"}</p>` +
        (j.adjuntos || []).map((a) => `<p>${esc(a.nombre)} · ${(Number(a.bytes) / 1024).toFixed(1)} KB · ${esc(a.sha256).slice(0, 12)}</p>`).join("") +
        `<p>Total: ${(Number(j.total_bytes) / 1048576).toFixed(2)} MB</p>` +
        (j.puede && !j.error_destinatarios ? `<button id="b-confirma-envio">Confirmar envío</button>` : `<p>${esc(j.motivo || j.error_destinatarios || "")}</p>`) +
        `</div>`;
      const b = document.getElementById("b-confirma-envio");
      if (b) b.addEventListener("click", async () => {
        const r2 = await fetch(`/api/informes/${actual.id}/enviar/confirmar`, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: JSON.stringify({ destinatarios: lista }) });
        const j2 = await r2.json();
        d.textContent = r2.ok ? "Enviado." : (j2.detail || "Error");
        if (r2.ok) lista();
      });
    });
    lista();
    UI.contexto("informes");
  });
})();
