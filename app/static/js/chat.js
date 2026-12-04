// Burbuja de chat: panel de 360 px, historial de sesion, ejemplos, copiar y borrar.
(function () {
  function el(id) { return document.getElementById(id); }
  function init() {
    if (el("burbuja")) return;
    const b = document.createElement("button");
    b.id = "burbuja";
    b.textContent = "?";
    b.setAttribute("aria-label", "Abrir chat");
    b.style.cssText = "position:fixed;right:1rem;bottom:1rem;width:3rem;height:3rem;border-radius:50%;z-index:40";
    document.body.appendChild(b);
    const p = document.createElement("div");
    p.id = "panel-chat";
    p.hidden = true;
    p.style.cssText = "position:fixed;right:1rem;bottom:4.5rem;width:360px;max-width:92vw;max-height:70vh;overflow:auto;z-index:40";
    p.innerHTML = `<div class="panel"><h3>Chat</h3>
      <div><button data-ej="¿Por qué bajó el margen?">¿Por qué bajó el margen?</button>
      <button data-ej="Explícame este gráfico">Explícame este gráfico</button></div>
      <div id="hist"></div>
      <input id="preg" type="text" placeholder="Pregunta…" aria-label="Pregunta" style="width:70%">
      <button id="envia">Enviar</button>
      <button id="borra">Borrar</button>
      <div id="resp"></div></div>`;
    document.body.appendChild(p);
    b.addEventListener("click", () => { p.hidden = !p.hidden; });
    p.querySelectorAll("[data-ej]").forEach((x) => x.addEventListener("click", () => {
      p.querySelector("#preg").value = x.dataset.ej;
      envia();
    }));
    p.querySelector("#envia").addEventListener("click", envia);
    p.querySelector("#borra").addEventListener("click", () => {
      sessionStorage.removeItem("chat_hist");
      p.querySelector("#hist").innerHTML = "";
      p.querySelector("#resp").innerHTML = "";
    });
    pintaHist();
    async function envia() {
      const q = p.querySelector("#preg").value.trim();
      if (!q) return;
      const vals = window.__kpisVisibles || {};
      let csrf = "";
      try { csrf = (await (await fetch("/api/csrf")).json()).csrf || ""; } catch (e) { /* anon */ }
      const r = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ pregunta: q, pantalla: document.title, filtros: {}, kpis_visibles: vals }),
      });
      const j = await r.json().catch(() => ({}));
      const h = JSON.parse(sessionStorage.getItem("chat_hist") || "[]");
      h.push({ q, a: j.texto || j.detail || "Error" });
      sessionStorage.setItem("chat_hist", JSON.stringify(h.slice(-20)));
      pintaHist();
      const d = p.querySelector("#resp");
      d.innerHTML = `<p>${(j.texto || "").slice(0, 2000)}</p>` +
        (j.fuente ? `<p><small>Fuente: ${j.fuente}</small></p>` : "") +
        (j.sql ? `<details><summary>Ver consulta</summary><pre>${j.sql}</pre></details>` : "");
      const cp = document.createElement("button");
      cp.textContent = window.__t("ui.copiar");
      cp.addEventListener("click", () => { try { navigator.clipboard.writeText(j.texto || ""); } catch (e) { /* portapapeles */ } });
      d.appendChild(cp);
    }
    function pintaHist() {
      const h = JSON.parse(sessionStorage.getItem("chat_hist") || "[]");
      p.querySelector("#hist").innerHTML = h.map((x) => `<div><strong>U:</strong> ${x.q.slice(0, 120)}<br><strong>IA:</strong> ${String(x.a).slice(0, 200)}</div>`).join("");
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
