// Campana de alertas: punto rojo con pendientes en la barra superior.
(function () {
  async function pinta() {
    let barra = document.querySelector("header.barra");
    if (!barra || document.getElementById("campana")) return;
    const a = document.createElement("a");
    a.id = "campana";
    a.href = "/alertas";
    a.setAttribute("aria-label", "Alertas");
    a.textContent = "Alertas (0)";
    barra.appendChild(a);
    try {
      const r = await (await fetch("/api/alertas")).json();
      a.textContent = "Alertas (" + (r.pendientes || 0) + ")";
      a.style.fontWeight = r.pendientes ? "bold" : "normal";
    } catch (e) { /* sin sesion */ }
  }
  document.addEventListener("DOMContentLoaded", () => {
    pinta();
    document.addEventListener("datos", pinta);
  });
})();
