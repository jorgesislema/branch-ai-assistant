// Pantalla de entrada: login, cambio obligado de clave y alta de doble factor.
(function () {
  let csrf = "";
  const siguiente = () => {
    const q = new URLSearchParams(window.location.search).get("next");
    return q && q.startsWith("/") ? q : "/";
  };
  function error(msg) {
    const el = document.getElementById("acceso-error");
    el.hidden = !msg;
    el.textContent = msg || "";
  }
  function muestra(id) {
    ["f-login", "f-clave", "f-totp", "f-recupero"].forEach((x) => {
      document.getElementById(x).hidden = x !== id;
    });
  }
  async function trasEntrar(datos) {
    if (datos.must_change_password) {
      muestra("f-clave");
      return;
    }
    await trasClave(datos.user);
  }
  async function trasClave(usuario) {
    // 2FA desactivado por ahora: entra directo. Para reactivar, volver a forzar setup aqui.
    window.location.href = siguiente();
  }
  document.addEventListener("DOMContentLoaded", async () => {
    UI.aplicaTema(UI.temaActual());
    document.querySelectorAll("[data-icono]").forEach(async (el) => {
      try {
        const r = await fetch("/static/icons/" + el.dataset.icono + ".svg");
        if (r.ok) el.insertAdjacentHTML("afterbegin", await r.text());
      } catch (e) { /* sin icono */ }
    });
    const marca = () => {
      const l = document.documentElement.lang === "en" ? "en" : "es";
      document.getElementById("idioma-es").setAttribute("aria-pressed", String(l !== "en"));
      document.getElementById("idioma-en").setAttribute("aria-pressed", String(l === "en"));
    };
    document.addEventListener("idioma", marca);
    marca();
    document.getElementById("idioma-es").addEventListener("click", () => window.__setIdioma("es"));
    document.getElementById("idioma-en").addEventListener("click", () => window.__setIdioma("en"));
    document.getElementById("tema").addEventListener("click", () => {
      const a = UI.temaActual();
      UI.aplicaTema(a === "claro" ? "oscuro" : a === "oscuro" ? "sistema" : "claro");
    });
    window.__setIdioma(localStorage.getItem("idioma") || "es");
    try {
      const r = await fetch("/api/me");
      if (r.ok) {
        window.location.href = siguiente();
        return;
      }
    } catch (e) { /* sin sesion: muestra el formulario */ }
    if (new URLSearchParams(window.location.search).get("expiro")) {
      error(window.__t("sesion.expiro"));
    }
    const ver = document.getElementById("l-ver");
    ver.addEventListener("click", () => {
      const c = document.getElementById("l-clave");
      const muestraClave = c.type === "password";
      c.type = muestraClave ? "text" : "password";
      ver.textContent = window.__t(muestraClave ? "sesion.ocultar" : "sesion.ver");
    });
    document.getElementById("f-login").addEventListener("submit", async (e) => {
      e.preventDefault();
      error("");
      const cuerpo = {
        username: document.getElementById("l-usuario").value,
        password: document.getElementById("l-clave").value,
        totp: document.getElementById("l-totp").value.trim(),
      };
      const r = await fetch("/api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) {
        error(j.detail || window.__t("chat.error"));
        return;
      }
      csrf = j.csrf;
      await trasEntrar(j);
    });
    document.getElementById("f-clave").addEventListener("submit", async (e) => {
      e.preventDefault();
      error("");
      const r = await fetch("/api/change-password", {
        method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ actual: document.getElementById("c-actual").value, nueva: document.getElementById("c-nueva").value }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) {
        error(j.detail || window.__t("chat.error"));
        return;
      }
      csrf = j.csrf;
      const yo = await (await fetch("/api/me")).json();
      await trasClave(yo);
    });
    document.getElementById("t-ok").addEventListener("click", async () => {
      error("");
      const r = await fetch("/api/totp/enable", {
        method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ codigo: document.getElementById("t-codigo").value.trim() }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) {
        error(j.detail || window.__t("chat.error"));
        return;
      }
      document.getElementById("r-lista").textContent = (j.recovery || []).join("\n");
      muestra("f-recupero");
    });
    document.getElementById("r-descarga").addEventListener("click", () => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([document.getElementById("r-lista").textContent], { type: "text/plain" }));
      a.download = "recuperacion.txt";
      a.click();
    });
    document.getElementById("r-abrir").addEventListener("click", () => {
      window.location.href = siguiente();
    });
  });
})();
