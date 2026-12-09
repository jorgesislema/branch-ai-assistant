// Estructura única de página (Tarea 24A): lateral, barra 56 px, filtros 48 px,
// franja de prueba y contenido. Cada HTML solo trae <div id="app"> y su contenido.
(function () {
  const GRUPOS = [
    { titulo: "shell.paneles", items: [
      { menu: "resumen", url: "/resumen", icono: "panel", titulo: "resumen.titulo" },
      { menu: "ventas", url: "/ventas", icono: "ventas", titulo: "ventas.titulo" },
      { menu: "gastos", url: "/gastos", icono: "gastos", titulo: "gastos.titulo" },
      { menu: "mantenimiento", url: "/mantenimiento", icono: "mantenimiento", titulo: "mantenimiento.titulo" },
      { menu: "personal", url: "/personal", icono: "personal", titulo: "personal.titulo" },
      { menu: "reclamos", url: "/reclamos", icono: "reclamos", titulo: "reclamos.titulo" },
      { menu: "comparador", url: "/comparador", icono: "comparador", titulo: "comparador.titulo" } ] },
    { titulo: "shell.datos", items: [
      { menu: "cargar", url: "/cargar", icono: "cargar", titulo: "carga.titulo" },
      { menu: "calidad", url: "/calidad", icono: "calidad", titulo: "calidad.titulo" },
      { menu: "gobierno", url: "/gobierno", icono: "gobierno", titulo: "gobierno.titulo" } ] },
    { titulo: "shell.control", items: [
      { menu: "auditoria", url: "/auditoria", icono: "auditoria", titulo: "auditoria.titulo" },
      { menu: "alertas", url: "/alertas", icono: "alertas", titulo: "alertas.titulo" },
      { menu: "informes", url: "/informes", icono: "informes", titulo: "informes.titulo" },
      { menu: "gobierno-ia", url: "/gobierno-ia", icono: "ia", titulo: "gobiernoia.titulo" } ] },
    { titulo: "shell.admin", admin: true, items: [
      { menu: "usuarios", url: "#", icono: "usuarios", titulo: "shell.usuarios", proximo: true },
      { menu: "dispositivos", url: "#", icono: "dispositivos", titulo: "shell.dispositivos", proximo: true } ] },
  ];
  function pagina() {
    const ds = (document.getElementById("app") || { dataset: {} }).dataset || {};
    return { menu: ds.menu || "", titulo: ds.titulo || "app.titulo",
             ruta: (ds.ruta || "app.inicio").split(","), filtros: ds.filtros === "1" };
  }
  const ICONOS = {};
  async function icono(nombre) {
    if (ICONOS[nombre] !== undefined) return ICONOS[nombre];
    try {
      const r = await fetch("/static/icons/" + nombre + ".svg");
      ICONOS[nombre] = r.ok ? await r.text() : "";
    } catch (e) { ICONOS[nombre] = ""; }
    return ICONOS[nombre];
  }
  function idioma() {
    return document.documentElement.lang === "en" ? "en" : (localStorage.getItem("idioma") || "es");
  }
  function meses() {
    const hoy = new Date();
    const out = [];
    for (let y = hoy.getFullYear() - 5; y <= hoy.getFullYear() + 2; y++)
      for (let m = 1; m <= 12; m++)
        out.push(String(y).padStart(4, "0") + "-" + String(m).padStart(2, "0"));
    return out;
  }
  function pintaMeses() {
    ["f-desde", "f-hasta"].forEach((id) => {
      const sel = document.getElementById(id);
      if (!sel) return;
      const antes = sel.value;
      sel.innerHTML = "";
      meses().forEach((ym) => {
        const o = document.createElement("option");
        o.value = ym;
        o.textContent = window.Formato ? window.Formato.mesCorto(ym) : ym;
        sel.appendChild(o);
      });
      sel.value = antes;
    });
  }
  function atajos() {
    const pon = (d, h) => {
      document.getElementById("f-desde").value = d;
      document.getElementById("f-hasta").value = h;
      ["f-desde", "f-hasta"].forEach((id) => document.getElementById(id).dispatchEvent(new Event("change")));
    };
    // Atajos desde el ultimo mes con datos (estado.js), no desde hoy.
    const por = (nombre) => () => {
      const r = window.__estado ? window.__estado.atajo(nombre) : null;
      if (r) pon(r.desde, r.hasta);
    };
    return [
      { a: "mes", f: por("mes") },
      { a: "trimestre", f: por("trimestre") },
      { a: "ano", f: por("ano") },
      { a: "anterior", f: por("anterior") },
      { a: "personalizado", f: () => { const s = document.getElementById("f-desde"); if (s) s.focus(); } },
    ];
  }
  async function aplicaIconos(raiz) {
    const els = (raiz || document).querySelectorAll("[data-icono]");
    for (const el of els) {
      if (!el.dataset.listo) {
        el.dataset.listo = "1";
        el.insertAdjacentHTML("afterbegin", await icono(el.dataset.icono));
      }
    }
  }
  async function menu(rol) {
    const nav = document.getElementById("lateral-nav");
    nav.innerHTML = "";
    for (const g of GRUPOS) {
      if (g.admin && rol !== "admin") continue;
      const t = document.createElement("div");
      t.className = "grupo-titulo";
      t.setAttribute("data-i18n", g.titulo);
      t.textContent = window.__t(g.titulo);
      nav.appendChild(t);
      const n = document.createElement("nav");
      for (const it of g.items) {
        const a = document.createElement("a");
        a.dataset.icono = it.icono;
        const span = document.createElement("span");
        span.className = "etiqueta";
        span.setAttribute("data-i18n", it.titulo);
        span.textContent = window.__t(it.titulo);
        a.appendChild(span);
        if (it.proximo) {
          a.setAttribute("aria-disabled", "true");
          a.title = window.__t("shell.proximo");
        } else {
          a.href = it.url;
        }
        if (pagina().menu === it.menu) a.classList.add("activo");
        n.appendChild(a);
      }
      nav.appendChild(n);
    }
    await aplicaIconos(nav);
  }
  async function usuario() {
    const caja = document.getElementById("usuario");
    if (!caja) return;
    let yo = null;
    try {
      const r = await fetch("/api/me");
      if (r.ok) yo = await r.json();
    } catch (e) { /* sin sesion */ }
    if (!yo || !yo.username) { caja.hidden = true; return; }
    caja.hidden = false;
    const ini = yo.username.slice(0, 2).toUpperCase();
    caja.innerHTML = `<button class="usuario" id="u-boton" aria-haspopup="true"><span class="iniciales">${ini}</span>` +
      `<span class="datos"><b></b><span></span></span></button><div class="menu-usuario" id="u-menu" hidden></div>`;
    caja.querySelector("b").textContent = yo.username;
    caja.querySelector(".datos span").textContent = yo.role;
    const despliega = () => {
      const m = document.getElementById("u-menu");
      m.hidden = !m.hidden;
      if (!m.hidden && !m.dataset.listo) {
        m.dataset.listo = "1";
        m.innerHTML = `<button data-a="clave">${window.__t("shell.cambiar_clave")}</button>` +
          `<button data-a="salir">${window.__t("shell.cerrar_sesion")}</button>`;
        m.querySelector('[data-a="salir"]').addEventListener("click", async () => {
          const csrf = await window.__csrf();
          await fetch("/api/logout", { method: "POST", headers: { "X-CSRF-Token": csrf } });
          try {
            if (window.__estado) window.__estado.limpiar();
            sessionStorage.clear();
          } catch (e) { /* salida */ }
          window.location.reload();
        });
        m.querySelector('[data-a="clave"]').addEventListener("click", () => {
          const cuerpo = document.createElement("div");
          cuerpo.innerHTML = `<label>${window.__t("shell.clave_actual")}<input type="password" id="c-act"></label><br>` +
            `<label>${window.__t("shell.clave_nueva")}<input type="password" id="c-nue"></label><br><button class="primario" id="c-ok">${window.__t("shell.guardar")}</button>`;
          window.UI.modal(window.__t("shell.cambiar_clave"), cuerpo);
          cuerpo.querySelector("#c-ok").addEventListener("click", async () => {
            const csrf = await window.__csrf();
            const r = await fetch("/api/change-password", { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: JSON.stringify({ actual: cuerpo.querySelector("#c-act").value, nueva: cuerpo.querySelector("#c-nue").value }) });
            window.UI.toast(r.ok ? window.__t("shell.clave_ok") : window.__t("shell.clave_no"));
            if (r.ok) document.querySelector(".modal-fondo").remove();
          });
        });
      }
    };
    caja.querySelector("#u-boton").addEventListener("click", despliega);
  }
  async function campana() {
    const n = document.getElementById("campana-num");
    if (!n) return;
    try {
      const r = await fetch("/api/alertas");
      if (r.ok) {
        const p = (await r.json()).pendientes || 0;
        n.textContent = String(p);
        n.hidden = !p;
      } else n.hidden = true;
    } catch (e) { n.hidden = true; }
  }
  function temaBoton() {
    const b = document.getElementById("tema");
    if (!b) return;
    b.setAttribute("aria-label", window.__t("shell.tema"));
    const t = window.UI.temaActual();
    const oscuro = t === "oscuro" || (t === "sistema" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    b.innerHTML = "";
    const i = document.createElement("span");
    i.dataset.icono = oscuro ? "sol" : "luna";
    b.appendChild(i);
    aplicaIconos(b);
  }
  function construye() {
    const pag = pagina();
    const app = document.getElementById("app");
    const contenido = app.querySelector("[data-pagina]");
    const secciones = contenido ? Array.from(contenido.childNodes) : [];
    app.innerHTML =
      `<aside class="lateral" id="lateral"><div class="logo"><span data-icono="logo"></span><span class="logo-nombre" data-i18n="app.titulo">Branch AI Assistant</span></div><div id="lateral-nav"></div>` +
      `<div class="pie"><a href="/about" data-i18n="app.acerca">Acerca de</a> · <span id="version"></span></div></aside>` +
      `<div class="columna">` +
      `<header class="barra"><button id="menu" class="btn-icono" aria-label="menu"><span data-icono="menu"></span></button>` +
      `<div class="titulo"><h1 data-i18n="${pag.titulo || "app.titulo"}"></h1><div class="ruta" data-ruta></div></div>` +
      `<div class="der"><span class="franja-vivo"><span class="punto" id="punto" aria-hidden="true"></span><span id="estado-vivo" data-i18n="vivo.conectando">Conectando…</span> <span id="hace"></span></span>` +
      `<a id="campana" href="/alertas" aria-label="Alertas"><span data-icono="alertas"></span><span class="num" id="campana-num" hidden>0</span></a>` +
      `<button id="tema" class="btn-icono" aria-label="tema"></button>` +
      `<span class="idioma"><button id="idioma-es">ES</button><button id="idioma-en">EN</button></span>` +
      `<span id="usuario" hidden></span></div></header>` +
      (pag.filtros ?
        `<div class="filtros"><label><span data-i18n="ui.sucursal">Sucursal</span> <select id="f-suc" aria-label="sucursal"></select></label>` +
        `<span class="atajos" data-atajos></span>` +
        `<label><span data-i18n="ui.desde">Desde</span> <select id="f-desde" aria-label="desde"></select></label>` +
        `<label><span data-i18n="ui.hasta">Hasta</span> <select id="f-hasta" aria-label="hasta"></select></label>` +
        `<label><input id="f-comp" type="checkbox" checked> <span data-i18n="ui.comparar">Comparar con periodo anterior</span></label>` +
        `<div data-chips></div></div>` : "") +
      `<div id="franja-prueba" hidden><span data-icono="aviso"></span><strong data-i18n="franja.texto">DATOS DE PRUEBA / TEST DATA</strong></div>` +
      `<main class="rejilla" id="contenido"></main></div>`;
    const ruta = app.querySelector("[data-ruta]");
    (pag.ruta || []).forEach((k, i) => {
      if (i) ruta.appendChild(document.createTextNode(" / "));
      const s = document.createElement("span");
      s.setAttribute("data-i18n", k);
      s.textContent = window.__t(k);
      ruta.appendChild(s);
    });
    const at = app.querySelector("[data-atajos]");
    if (at) atajos().forEach((x) => {
      const b = document.createElement("button");
      b.dataset.a = x.a;
      b.setAttribute("data-i18n", "filtros." + x.a);
      b.textContent = window.__t("filtros." + x.a);
      b.addEventListener("click", () => { document.querySelectorAll(".atajos button").forEach((o) => o.setAttribute("aria-pressed", "false")); b.setAttribute("aria-pressed", "true"); x.f(); });
      at.appendChild(b);
    });
    const cont = document.getElementById("contenido");
    secciones.forEach((s) => cont.appendChild(s));
    if (contenido) contenido.remove();
    if (localStorage.getItem("lateral") === "cerrada") document.getElementById("lateral").classList.add("cerrada");
    document.getElementById("menu").addEventListener("click", () => {
      const l = document.getElementById("lateral");
      l.classList.toggle("cerrada");
      localStorage.setItem("lateral", l.classList.contains("cerrada") ? "cerrada" : "abierta");
    });
    document.getElementById("tema").addEventListener("click", () => {
      const a = window.UI.temaActual();
      window.UI.aplicaTema(a === "claro" ? "oscuro" : a === "oscuro" ? "sistema" : "claro");
    });
    document.addEventListener("tema", temaBoton);
    document.addEventListener("idioma", () => { temaBoton(); const cb = document.getElementById("campana"); if (cb) cb.setAttribute("aria-label", window.__t("alertas.titulo")); });
    temaBoton();
    pintaMeses();
    // El periodo por defecto lo pone estado.js (ultimos 12 meses con datos).
    // Cada cambio del usuario se guarda en la direccion y en sessionStorage.
    ["f-suc", "f-desde", "f-hasta", "f-comp"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener("change", () => { if (window.__estado) window.__estado.cambio(); });
    });
    document.addEventListener("change", (e) => {
      if (e.target && e.target.closest && e.target.closest("#f-sucs") && window.__estado) window.__estado.cambio();
    });
    aplicaIconos(app);
    marcaIdioma();
    fetch("/health").then((r) => r.json()).then((j) => {
      const v = document.getElementById("version");
      if (v && j.version) v.textContent = "v" + j.version;
    }).catch(() => {});
  }
  function marcaIdioma() {
    const l = idioma();
    const es = document.getElementById("idioma-es");
    if (es) {
      es.setAttribute("aria-pressed", String(l !== "en"));
      document.getElementById("idioma-en").setAttribute("aria-pressed", String(l === "en"));
    }
  }
  window.__csrf = async function () {
    try {
      const r = await fetch("/api/csrf");
      if (r.ok) return (await r.json()).csrf || "";
    } catch (e) { /* sin sesion */ }
    return "";
  };
  async function cargaEstado() {
    if (window.__estado) return window.__estado;
    try {
      await new Promise((res, rej) => {
        const s = document.createElement("script");
        s.src = "/static/js/estado.js";
        s.onload = res;
        s.onerror = rej;
        document.head.appendChild(s);
      });
    } catch (e) { /* sin estado */ }
    return window.__estado || null;
  }
  window.__listo = null;
  window.__estadoListo = null;
  document.addEventListener("DOMContentLoaded", () => {
    construye();
    document.addEventListener("idioma", async () => { marcaIdioma(); pintaMeses(); await menu(window.__rol); if (window.__estado) window.__estado.enlaces(); });
    window.__estadoListo = (async () => {
      await cargaEstado();
      if (window.__estado) return window.__estado.inicio();
      return null;
    })();
    window.__listo = (async () => {
      try {
        const r = await fetch("/api/kpis/definitions");
        if (r.ok) {
          window.__MEJORSI = {};
          (await r.json()).definiciones.forEach((d) => { window.__MEJORSI[d.id] = d.mejor_si; });
        }
      } catch (e) { /* sin sesion */ }
      let rol = null;
      try {
        const r = await fetch("/api/me");
        if (r.ok) rol = (await r.json()).role;
      } catch (e) { /* sin sesion */ }
      window.__rol = rol;
      await menu(rol);
      if (window.__estado) window.__estado.enlaces();
      await usuario();
      await campana();
      document.addEventListener("datos", campana);
    })();
  });
})();
