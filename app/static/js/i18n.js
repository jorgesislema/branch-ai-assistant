// Conmutador de idioma ES/EN. Aplica data-i18n="seccion.clave" y guarda la eleccion.
(function () {
  async function aplica(idioma) {
    try {
      const r = await fetch("/static/i18n/" + idioma + ".json");
      const t = await r.json();
      window.I18N_DICT = t;
      document.querySelectorAll("[data-i18n]").forEach((el) => {
        const partes = el.getAttribute("data-i18n").split(".");
        let v = t;
        for (const p of partes) v = v ? v[p] : null;
        if (typeof v === "string") el.textContent = v;
      });
      document.documentElement.lang = idioma;
      localStorage.setItem("idioma", idioma);
      document.dispatchEvent(new CustomEvent("idioma", { detail: idioma }));
    } catch (e) { /* sin idioma, se queda el texto base */ }
  }
  window.__t = function (clave) {
    const d = window.I18N_DICT || {};
    const partes = String(clave).split(".");
    let v = d;
    for (const p of partes) v = v ? v[p] : null;
    return typeof v === "string" ? v : clave;
  };
  document.addEventListener("DOMContentLoaded", () => {
    const b = document.getElementById("idioma");
    if (b) b.addEventListener("click", () => {
      const actual = localStorage.getItem("idioma") || "es";
      aplica(actual === "es" ? "en" : "es");
    });
    aplica(localStorage.getItem("idioma") || "es");
  });
})();
