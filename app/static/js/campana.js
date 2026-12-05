// Campana de alertas: numero de pendientes en la barra superior.
(function () {
  async function pinta() {
    const num = document.getElementById("campana-num");
    if (num) {
      try {
        const r = await fetch("/api/alertas");
        if (r.ok) {
          const p = (await r.json()).pendientes || 0;
          num.textContent = String(p);
          num.hidden = !p;
        } else num.hidden = true;
      } catch (e) { num.hidden = true; }
      return;
    }
    let barra = document.querySelector("header.barra");
    if (!barra || document.getElementById("campana")) return;
    const a = document.createElement("a");
    a.id = "campana";
    a.href = "/alertas";
    a.textContent = window.__t("alertas.titulo") + " (0)";
    barra.appendChild(a);
    try {
      const r = await (await fetch("/api/alertas")).json();
      a.textContent = window.__t("alertas.titulo") + " (" + (r.pendientes || 0) + ")";
      a.style.fontWeight = r.pendientes ? "bold" : "normal";
    } catch (e) { /* sin sesion */ }
  }
  document.addEventListener("DOMContentLoaded", () => {
    pinta();
    document.addEventListener("datos", pinta);
  });
})();
