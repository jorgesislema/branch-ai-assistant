// Pantalla Cargar datos: vista previa, errores, confirmacion y eventos en vivo.
(function () {
  let vista = null;
  let csrf = null;
  let ultima = 0;

  function marcaVivo(texto, color) {
    const e = document.getElementById("estado-vivo");
    const p = document.getElementById("punto");
    if (e) e.textContent = texto;
    if (p) p.style.color = color;
  }

  function hace() {
    const el = document.getElementById("hace");
    if (!el || !ultima) return;
    el.textContent = "Datos actualizados hace " + Math.max(0, Math.round((Date.now() - ultima) / 1000)) + " s";
  }
  setInterval(hace, 1000);

  function conecta() {
    const ev = new EventSource("/api/events");
    ev.onopen = () => marcaVivo("En vivo", "green");
    ev.onmessage = (m) => { ultima = Date.now(); hace(); };
    ev.onerror = () => { marcaVivo("Sin conexión", "orange"); ev.close(); setTimeout(conecta, 3000); };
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
    if (!r.ok) { alert(j.detail || "Error"); return; }
    vista = j;
    document.getElementById("tarjeta").hidden = false;
    document.getElementById("tabla").textContent = j.table || "(desconocida)";
    document.getElementById("resumen").textContent = j.rows_read + " filas leídas, " + j.rows_ok + " correctas, " + j.total_errors + " con errores";
    const tb = document.querySelector("#errores tbody");
    tb.innerHTML = "";
    (j.errors || []).forEach((e) => {
      const tr = document.createElement("tr");
      tr.innerHTML = "<td>" + (e.row || "") + "</td><td>" + (e.column || "") + "</td><td>" + (e.value || "") + "</td><td>" + e.message + "</td>";
      tb.appendChild(tr);
    });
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
      document.getElementById("tarjeta").hidden = true;
    });
    document.getElementById("confirmar").addEventListener("click", async () => {
      if (!vista || !vista.can_commit) { alert("Hay errores. Corrige el archivo y vuelve a subirlo"); return; }
      const r = await fetch("/api/upload/commit", {
        method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf || "" },
        body: JSON.stringify({ preview_id: vista.id, mode: "append" }),
      });
      const j = await r.json();
      if (r.ok) { ultima = Date.now(); alert("Archivo listo para cargar"); }
      else alert(j.detail || "Error");
    });
  });
})();
