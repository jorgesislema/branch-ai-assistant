// Pantalla Cargar datos: vista previa, errores, confirmacion y eventos en vivo.
(function () {
  let vista = null;
  let csrf = null;
  let ultima = 0;

  function esc(v) {
    return String(v ?? "").replace(/[&<>"'`=]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "`": "&#96;", "=": "&#61;"}[c]));
  }

  function marcaVivo(texto, color) {
    const e = document.getElementById("estado-vivo");
    const p = document.getElementById("punto");
    if (e) e.textContent = texto;
    if (p) p.style.color = color;
  }

  function hace() {
    const el = document.getElementById("hace");
    if (!el || !ultima) return;
    el.textContent = window.__t("vivo.hace") + " " + Math.max(0, Math.round((Date.now() - ultima) / 1000)) + " s";
  }
  setInterval(hace, 1000);

  function conecta() {
    const ev = new EventSource("/api/events");
    ev.onopen = () => marcaVivo(window.__t("vivo.en_vivo"), "green");
    ev.onmessage = (m) => { ultima = Date.now(); hace(); };
    ev.onerror = () => { marcaVivo(window.__t("vivo.sin_conexion"), "orange"); ev.close(); setTimeout(conecta, 3000); };
  }

  async function estado() {
    try {
      const r = await fetch("/api/status/test-data");
      if (r.ok && (await r.json()).test_data) document.getElementById("franja-prueba").hidden = false;
    } catch (e) { /* sin sesion */ }
    try {
      const r = await fetch("/api/csrf");
      if (r.ok) {
        const u = await r.json();
        const b = document.getElementById("plantilla");
        if (b) b.href = "/api/upload/template/facturacion_clientes";
      }
    } catch (e) { /* demo */ }
  }

  async function sube(f) {
    const fd = new FormData();
    fd.append("archivo", f);
    if (document.getElementById("es-prueba").checked) fd.append("es_prueba", "1");
    const r = await fetch("/api/upload/preview", { method: "POST", headers: { "X-CSRF-Token": csrf || "" }, body: fd });
    const j = await r.json();
    if (!r.ok) { alert(j.detail || window.__t("chat.error")); return; }
    vista = j;
    try {
      sessionStorage.setItem("carga_pendiente", JSON.stringify({
        id: j.id, tabla: j.table, nombre: j.filename,
        leidas: j.rows_read, correctas: j.rows_ok, errores: j.total_errors,
        puede: j.can_commit,
      }));
    } catch (e) { /* memoria */ }
    document.getElementById("tarjeta").hidden = false;
    document.getElementById("tabla").textContent = j.table || "(desconocida)";
    document.getElementById("resumen").textContent = j.rows_read + " " + window.__t("carga.r_leidas") + ", " + j.rows_ok + " " + window.__t("carga.r_correctas") + ", " + j.total_errors + " " + window.__t("carga.r_errores");
    const tb = document.querySelector("#errores tbody");
    tb.innerHTML = "";
    (j.errors || []).forEach((e) => {
      const tr = document.createElement("tr");
      const tds = [e.row ?? "", e.column ?? "", e.value ?? "", e.message ?? ""];
      tds.forEach((v) => {
        const td = document.createElement("td");
        td.textContent = String(v);
        tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }

  // Si se cambio de pantalla con una vista previa abierta, al volver aparece
  // el aviso con Seguir y Descartar. Seguir restaura el resumen y el commit
  // usa el id guardado en el servidor; si ya vencio lo dice.
  function pintaPendiente() {
    let g = null;
    try { g = JSON.parse(sessionStorage.getItem("carga_pendiente") || "null"); } catch (e) { g = null; }
    if (!g || !g.id) return;
    let b = document.getElementById("aviso-pendiente");
    if (!b) {
      b = document.createElement("div");
      b.id = "aviso-pendiente";
      b.className = "panel";
      const p = document.createElement("p");
      p.id = "aviso-pendiente-texto";
      b.appendChild(p);
      const s = document.createElement("button");
      s.id = "aviso-seguir";
      s.className = "primario";
      const d = document.createElement("button");
      d.id = "aviso-descartar";
      b.appendChild(s);
      b.appendChild(document.createTextNode(" "));
      b.appendChild(d);
      const zona = document.getElementById("zona");
      if (zona && zona.parentNode) zona.parentNode.insertBefore(b, zona);
      else document.body.prepend(b);
      s.addEventListener("click", () => {
        vista = { id: g.id, can_commit: g.puede };
        document.getElementById("tarjeta").hidden = false;
        document.getElementById("tabla").textContent = g.tabla || "";
        document.getElementById("resumen").textContent =
          g.leidas + " " + window.__t("carga.r_leidas") + ", " +
          g.correctas + " " + window.__t("carga.r_correctas") + ", " +
          g.errores + " " + window.__t("carga.r_errores") + " (" + (g.nombre || "") + ")";
        b.hidden = true;
      });
      d.addEventListener("click", () => {
        vista = null;
        try { sessionStorage.removeItem("carga_pendiente"); } catch (e) { /* memoria */ }
        document.getElementById("tarjeta").hidden = true;
        b.hidden = true;
      });
    }
    b.hidden = false;
    b.querySelector("#aviso-pendiente-texto").textContent = window.__t("carga.sin_confirmar");
    b.querySelector("#aviso-seguir").textContent = window.__t("carga.seguir");
    b.querySelector("#aviso-descartar").textContent = window.__t("carga.descartar");
  }

  document.addEventListener("DOMContentLoaded", () => {
    conecta();
    estado();
    fetch("/api/csrf").then((r) => r.json()).then((u) => { csrf = u.csrf || csrf; }).catch(() => {});
    document.querySelectorAll("form").forEach(() => {});
    const zona = document.getElementById("zona");
    const inp = document.getElementById("archivo");
    zona.addEventListener("click", () => inp.click());
    inp.addEventListener("change", () => { if (inp.files[0]) sube(inp.files[0]); });
    document.getElementById("cancelar").addEventListener("click", () => {
      vista = null;
      try { sessionStorage.removeItem("carga_pendiente"); } catch (e) { /* memoria */ }
      document.getElementById("tarjeta").hidden = true;
      const b = document.getElementById("aviso-pendiente");
      if (b) b.hidden = true;
    });
    document.getElementById("confirmar").addEventListener("click", async () => {
      if (!vista || !vista.can_commit) { alert(window.__t("carga.hay_errores")); return; }
      const r = await fetch("/api/upload/commit", {
        method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf || "" },
        body: JSON.stringify({ preview_id: vista.id, mode: "append" }),
      });
      const j = await r.json();
      if (r.ok) {
        ultima = Date.now();
        try { sessionStorage.removeItem("carga_pendiente"); } catch (e) { /* memoria */ }
        const b = document.getElementById("aviso-pendiente");
        if (b) b.hidden = true;
        alert(window.__t("carga.listo"));
      }
      else if (r.status === 404) {
        try { sessionStorage.removeItem("carga_pendiente"); } catch (e) { /* memoria */ }
        alert(window.__t("carga.vencida"));
      }
      else alert(j.detail || window.__t("chat.error"));
    });
    pintaPendiente();
  UI.contexto("cargar");
  });
})();
