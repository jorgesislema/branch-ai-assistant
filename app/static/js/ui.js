// Sistema de diseno: tema, tarjetas, paneles, tablas, ECharts, filtros y paleta.
(function () {
  const UI = {};
  window.UI = UI;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  UI.temaActual = function () {
    return document.documentElement.dataset.tema || localStorage.getItem("tema") || "sistema";
  };
  UI.esc = function (v) {
    return String(v ?? "").replace(/[&<>"'`=]/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "`": "&#96;", "=": "&#61;",
    }[c]));
  };
  UI.aplicaTema = function (t) {
    if (t === "sistema") delete document.documentElement.dataset.tema;
    else document.documentElement.dataset.tema = t === "oscuro" ? "oscuro" : "claro";
    localStorage.setItem("tema", t);
    document.dispatchEvent(new CustomEvent("tema", { detail: t }));
  };
  UI._charts = [];
  // Redibuja cada grafico cuando su caja cambia (menu plegado, ventana, pestana oculta).
  function _redibujaTodas() {
    UI._charts.forEach((x) => { try { if (x.g && !x.g.isDisposed()) x.g.resize(); } catch (e) { /* resize */ } });
  }
  function _registra(g, el) {
    UI._charts.push({ g, el });
    if (!UI._resizeListo) {
      UI._resizeListo = true;
      let t = null;
      const re = () => { clearTimeout(t); t = setTimeout(_redibujaTodas, 150); };
      window.addEventListener("resize", re);
      // Al plegar el menu, cambiar tema/idioma o volver a una pestana visible.
      document.addEventListener("tema", re);
      document.addEventListener("idioma", re);
      document.addEventListener("visibilitychange", () => { if (!document.hidden) re(); });
      if (window.ResizeObserver) {
        UI._ro = new ResizeObserver(() => { re(); });
      }
    }
    if (UI._ro && el) { try { UI._ro.observe(el); } catch (e) { /* observe */ } }
  }
  // Crea el grafico enseguida y devuelve la instancia (sin diferir).
  function _inicia(el, opcion) {
    if (!window.echarts) return null;
    try {
      const viejo = window.echarts.getInstanceByDom(el);
      if (viejo) viejo.dispose();
    } catch (e) { /* dispose */ }
    const g = window.echarts.init(el, null, { renderer: "svg" });
    const base = Object.assign(UI.echartsTema(), opcion);
    if (reduce) base.animationDuration = 0;
    g.setOption(base);
    _registra(g, el);
    // Si la caja aun mide 0 (pestana oculta, rejilla sin layout), reintenta.
    let n = 0;
    (function re() {
      try { g.resize(); } catch (e) { /* resize */ }
      if ((el.clientWidth === 0 || el.clientHeight === 0) && n++ < 30) requestAnimationFrame(re);
    })();
    return g;
  }
  // Quita los meses sin dato del principio y del final para no estirar la linea.
  UI._recortaSerie = function (serie) {
    let i = 0, j = (serie || []).length - 1;
    while (i <= j && (serie[i].valor === null || serie[i].valor === undefined)) i++;
    while (j >= i && (serie[j].valor === null || serie[j].valor === undefined)) j--;
    return i > j ? [] : serie.slice(i, j + 1);
  };
  UI.echartsTema = function () {
    const oscuro = UI.temaActual() === "oscuro" ||
      (UI.temaActual() === "sistema" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    return {
      backgroundColor: "transparent",
      textStyle: { color: oscuro ? "#f4f4f5" : "#1b1b1e", fontFamily: "system-ui, sans-serif" },
      tooltip: { backgroundColor: oscuro ? "#34343b" : "#ffffff", borderColor: "#d4d4d8", textStyle: { color: oscuro ? "#f4f4f5" : "#1b1b1e" } },
      grid: { containLabel: true },
      animationDuration: reduce ? 0 : 400,
    };
  };
  UI.formato = function (v, unidad) {
    if (v === null || v === undefined) return "—";
    const lang = document.documentElement.lang === "en" ? "en-US" : "es-EC";
    if (unidad === "USD") return new Intl.NumberFormat(lang, { style: "currency", currency: "USD" }).format(v);
    if (unidad === "%") return new Intl.NumberFormat(lang, { maximumFractionDigits: 1 }).format(v) + " %";
    return new Intl.NumberFormat(lang, { maximumFractionDigits: 2 }).format(v);
  };
  UI.semaforo = function (estado) {
    const mapa = { verde: ["●", "ui.sema_verde", "verde"], amarillo: ["▲", "ui.sema_ambar", "ambar"], amarillo2: ["▲", "ui.sema_ambar", "ambar"], rojo: ["■", "ui.sema_rojo", "rojo"], info: ["○", "ui.sema_info", ""], sin_datos: ["○", "ui.sin_datos", ""] };
    const m = mapa[estado] || mapa.sin_datos;
    return `<span class="semaforo ${m[2]}" role="img" aria-label="${window.__t(m[1])}"><span class="pto" aria-hidden="true">${m[0]}</span> ${window.__t(m[1])}</span>`;
  };
  UI.tarjetaKPI = function (el, d) {
    let delta = "";
    if (d.delta !== null && d.delta !== undefined) {
      if (window.Formato) {
        const c = window.Formato.cambio(d.delta, d.mejorSi);
        const clase = c.bueno === null ? "" : c.bueno ? "kpi-bien" : "kpi-mal";
        delta = `<span class="kpi-cambio ${clase}"><span aria-hidden="true">${c.flecha}</span> ${c.texto} ${window.__t("ui.delta_antes")}</span>`;
      } else {
        delta = `<span class="${d.delta >= 0 ? "kpi-delta-subio" : "kpi-delta-bajo"}" aria-label="${d.delta}%">${d.delta >= 0 ? "▲" : "▼"} ${d.delta}% ${window.__t("ui.delta_antes")}</span>`;
      }
    }
    // El pie y el aviso van dentro de la tarjeta para que nada quede suelto debajo.
    const pie = d.pie ? `<div class="datos-al"></div>` : "";
    const aviso = (d.avisos && d.avisos.length) ? `<div class="aviso-kpi" role="note"></div>` : "";
    el.innerHTML = `<div class="tarjeta${aviso ? " con-aviso" : ""}"><h3></h3>` +
      `<div class="kpi-valor">${UI.formato(d.valor, d.unidad)}</div>` +
      `<div>${delta} ${UI.semaforo(d.estado)}</div>${aviso}<div class="mini"></div>${pie}</div>`;
    el.querySelector("h3").textContent = d.titulo;
    if (d.pie) el.querySelector(".datos-al").textContent = d.pie;
    if (aviso) el.querySelector(".aviso-kpi").textContent = d.avisos.filter(Boolean).slice(0, 1).join(" ");
    UI.miniTendencia(el.querySelector(".mini"), d.serie || []);
  };
  // Mini tendencia de la tarjeta KPI: barras SVG dibujadas a mano, sin ECharts.
  // Antes era una linea de ECharts y se veia cortada: los meses sin dato
  // partian la linea y el grafico no siempre tomaba el tamano de su caja.
  // Las barras usan un viewBox fijo, asi nunca se salen de la caja, y un mes
  // sin dato se ve como un hueco (no como cero).
  UI.miniTendencia = function (mini, serieOriginal) {
    if (!mini) return;
    const serie = UI._recortaSerie(serieOriginal).slice(-12);
    const num = (v) => (v === null || v === undefined || v === "" || isNaN(Number(v)) ? null : Number(v));
    const valores = serie.map((p) => num(p.valor));
    const validos = valores.filter((v) => v !== null);
    mini.textContent = "";
    if (validos.length < 2) {
      const s = document.createElement("span");
      s.className = "sin-tendencia";
      s.textContent = window.__t("ui.sin_tendencia");
      mini.appendChild(s);
      return;
    }
    const ancho = 120, alto = 32, sep = 2;
    const mx = Math.max(0, ...validos), mn = Math.min(0, ...validos);
    const rango = mx - mn || 1;
    const ceroY = alto * (mx / rango);
    const anchoBarra = Math.max(2, (ancho - sep * (valores.length - 1)) / valores.length);
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `0 0 ${ancho} ${alto}`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("class", "mini-barras");
    svg.setAttribute("role", "img");
    const primero = validos[0], ultimo = validos[validos.length - 1];
    svg.setAttribute("aria-label", `${window.__t("ui.tendencia")}: ${UI.formato(primero)} → ${UI.formato(ultimo)}`);
    valores.forEach((v, i) => {
      if (v === null) return;
      const h = Math.max(1, Math.abs(v) / rango * alto);
      const r = document.createElementNS(ns, "rect");
      r.setAttribute("x", (i * (anchoBarra + sep)).toFixed(2));
      r.setAttribute("y", (v >= 0 ? ceroY - h : ceroY).toFixed(2));
      r.setAttribute("width", anchoBarra.toFixed(2));
      r.setAttribute("height", h.toFixed(2));
      r.setAttribute("rx", "1.5");
      // El ultimo mes resaltado; los negativos con el color de alerta.
      let clase = i === valores.length - 1 ? "ultima" : "barra";
      if (v < 0) clase += " negativa";
      r.setAttribute("class", clase);
      const t = document.createElementNS(ns, "title");
      t.textContent = `${serie[i].mes}: ${UI.formato(v)}`;
      r.appendChild(t);
      svg.appendChild(r);
    });
    mini.appendChild(svg);
  };
  // Contexto que cada pantalla registra para el chat (Tarea A3): id fijo,
  // titulo, filtros de estado.js, KPIs ya calculados y nombres de graficos.
  UI.contexto = function (pantalla) {
    const kpis = window.__kpisVisibles || {};
    const filtros = window.__filtrosActivos || {};
    let graficos = [];
    try {
      graficos = [...document.querySelectorAll(".panel h3")].map((h) => h.textContent).slice(0, 12);
    } catch (e) { /* sin paneles */ }
    window.__contextoPantalla = { pantalla, titulo: document.title, filtros, kpis, graficos };
  };
  // Un solo boton de menu (tres puntos) por panel: ver como tabla,
  // descargar PNG, descargar CSV y explicame (abre el chat con contexto).
  function _filasDeOpcion(op) {
    // Saca filas genericas desde la opcion de ECharts ya dibujada.
    // getOption devuelve los ejes como arreglos: se toma el primero.
    try {
      const o = op || {};
      const xa = Array.isArray(o.xAxis) ? o.xAxis[0] : o.xAxis;
      const ya = Array.isArray(o.yAxis) ? o.yAxis[0] : o.yAxis;
      const series = o.series || [];
      const cat = (xa && xa.data) || (ya && ya.data) || [];
      if (series.length === 1 && series[0].type === "pie") {
        const datos = series[0].data || [];
        return { columnas: ["nombre", "valor"], filas: datos.map((d) => ({ nombre: d.name, valor: d.value })) };
      }
      if (cat && cat.length && series.length && series.every((s) => Array.isArray(s.data) && s.data.length === cat.length)) {
        const columnas = ["categoria"].concat(series.map((s, i) => s.name || ("serie" + (i + 1))));
        const filas = cat.map((c, j) => {
          const f = { categoria: c };
          series.forEach((s, i) => { f[columnas[i + 1]] = (s.data || [])[j]; });
          return f;
        });
        return { columnas, filas };
      }
    } catch (e) { /* sin filas */ }
    return { columnas: [], filas: [] };
  }
  UI.panel = function (el, titulo) {
    el.textContent = "";
    const caja = document.createElement("div");
    caja.className = "panel";
    const cab = document.createElement("div");
    cab.className = "panel-cab";
    const h = document.createElement("h3");
    h.textContent = titulo;
    cab.appendChild(h);
    const env = document.createElement("div");
    env.className = "menu-env";
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "menu-boton";
    boton.setAttribute("aria-label", window.__t("ui.menu"));
    boton.setAttribute("aria-haspopup", "true");
    boton.textContent = "⋮";
    const lista = document.createElement("div");
    lista.className = "menu-lista";
    lista.hidden = true;
    lista.setAttribute("role", "menu");
    const cuerpo = document.createElement("div");
    cuerpo.className = "cuerpo";
    const alt = document.createElement("div");
    alt.className = "alt";
    alt.hidden = true;
    const cierra = () => { lista.hidden = true; };
    const acc = (clave) => {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("role", "menuitem");
      b.textContent = window.__t(clave);
      b.addEventListener("click", () => { cierra(); menuAccion(el, clave, cuerpo, alt); });
      return b;
    };
    ["ui.ver_tabla", "ui.exportar_img", "ui.exportar_datos", "ui.explicame"].forEach((c) => lista.appendChild(acc(c)));
    boton.addEventListener("click", (e) => {
      e.stopPropagation();
      const abre = lista.hidden;
      document.querySelectorAll(".menu-lista").forEach((m) => { m.hidden = true; });
      lista.hidden = !abre;
    });
    document.addEventListener("click", (e) => { if (!env.contains(e.target)) cierra(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") cierra(); });
    env.appendChild(boton);
    env.appendChild(lista);
    cab.appendChild(env);
    caja.appendChild(cab);
    caja.appendChild(cuerpo);
    caja.appendChild(alt);
    el.appendChild(caja);
    return cuerpo;
  };
  function menuAccion(el, clave, cuerpo, alt) {
    const g = el.querySelector(".grafico") ? window.echarts.getInstanceByDom(el.querySelector(".grafico")) : null;
    const op = (g && !g.isDisposed() && g.getOption()) || null;
    if (clave === "ui.ver_tabla") {
      if (!alt.hidden) { alt.hidden = true; cuerpo.hidden = false; try { if (g) g.resize(); } catch (e) {} return; }
      const t = _filasDeOpcion(op);
      if (!t.filas.length) { window.UI.toast(window.__t("ui.sin_datos")); return; }
      cuerpo.hidden = true;
      alt.hidden = false;
      UI.tabla(alt, t.columnas, t.filas);
      return;
    }
    if (clave === "ui.exportar_img") {
      if (!g || g.isDisposed()) { window.UI.toast(window.__t("ui.sin_datos")); return; }
      try {
        const a = document.createElement("a");
        a.href = g.getDataURL({ pixelRatio: 2, backgroundColor: getComputedStyle(document.body).backgroundColor });
        a.download = "grafico.png";
        a.click();
      } catch (e) { window.UI.toast(window.__t("ui.sin_datos")); }
      return;
    }
    if (clave === "ui.exportar_datos") {
      const t = _filasDeOpcion(op);
      if (!t.filas.length) { window.UI.toast(window.__t("ui.sin_datos")); return; }
      const csv = [t.columnas.join(",")].concat(t.filas.map((r) => t.columnas.map((c) => JSON.stringify(r[c] ?? "")).join(","))).join("\n");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      a.download = "grafico.csv";
      a.click();
      return;
    }
    const burbuja = document.getElementById("burbuja");
    if (burbuja) burbuja.click();
    const inp = document.getElementById("preg");
    if (inp) { inp.value = window.__t("chat.ej2"); inp.focus(); }
  }
  UI.grafico = function (el, opcion, filasTabla) {
    if (!window.echarts) { el.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`; return null; }
    const g = _inicia(el, opcion);
    el._tablaAlt = filasTabla || [];
    return g;
  };
  UI.tabla = function (el, columnas, filas, nombres) {
    let ord = 0, dir = 1, q = "", pag = 0;
    const POR = 10;
    const tit = nombres || columnas;
    el.style.overflowX = "auto";
    function pinta() {
      let fs = filas.filter((r) => !q || columnas.some((c) => String(r[c]).toLowerCase().includes(q)));
      fs = fs.slice().sort((a, b) => (String(a[columnas[ord]]) < String(b[columnas[ord]]) ? -dir : dir));
      const tot = Math.max(1, Math.ceil(fs.length / POR));
      pag = Math.min(pag, tot - 1);
      const vis = fs.slice(pag * POR, pag * POR + POR);
      const esc = UI.esc;
      el.innerHTML = `<input type="search" placeholder="${esc(window.__t("ui.buscar"))}" aria-label="${esc(window.__t("ui.buscar"))}">` +
        `<table class="datos"><thead><tr>${columnas.map((c, i) => `<th><button data-i="${i}">${esc(tit[i])}</button></th>`).join("")}</tr></thead>` +
        `<tbody>${vis.map((r) => `<tr>${columnas.map((c) => `<td>${esc(r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table>` +
        `<div><button data-p="-1">‹</button> ${pag + 1}/${tot} <button data-p="1">›</button> ` +
        `<button data-x="1">${esc(window.__t("ui.exportar_datos"))}</button></div>`;
      el.querySelector("input").value = q;
      el.querySelector("input").addEventListener("input", (e) => { q = e.target.value.toLowerCase(); pag = 0; pinta(); });
      el.querySelectorAll("th button").forEach((b) => b.addEventListener("click", () => {
        const i = Number(b.dataset.i);
        if (ord === i) dir = -dir; else { ord = i; dir = 1; }
        pinta();
      }));
      el.querySelectorAll("[data-p]").forEach((b) => b.addEventListener("click", () => { pag += Number(b.dataset.p); pinta(); }));
      const x = el.querySelector("[data-x]");
      if (x) x.addEventListener("click", () => {
        const csv = [tit.join(",")].concat(fs.map((r) => columnas.map((c) => JSON.stringify(r[c] ?? "")).join(","))).join("\n");
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
        a.download = "tabla.csv";
        a.click();
      });
    }
    pinta();
  };
  const filtros = {};
  UI.emitFiltro = function (clave, valor) {
    if (valor === null) delete filtros[clave]; else filtros[clave] = valor;
    document.dispatchEvent(new CustomEvent("filtro", { detail: { clave, valor, todos: Object.assign({}, filtros) } }));
    UI.chips();
  };
  UI.onFiltro = function (fn) { document.addEventListener("filtro", (e) => fn(e.detail)); };
  UI.chips = function () {
    document.querySelectorAll("[data-chips]").forEach((el) => {
      el.innerHTML = Object.entries(filtros).map(([k, v]) =>
        `<span class="chip">${k}: ${v} <button data-q="${k}" aria-label="${window.__t("ui.quitar")}">×</button></span>`).join("");
      el.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => UI.emitFiltro(b.dataset.q, null)));
    });
  };
  UI.vivo = function (punto, texto, hace) {
    let ultima = 0;
    setInterval(() => {
      if (hace && ultima) hace.textContent = `${window.__t("vivo.hace")} ${Math.max(0, Math.round((Date.now() - ultima) / 1000))} s`;
    }, 1000);
    function conecta() {
      const ev = new EventSource("/api/events");
      ev.onopen = () => { texto.textContent = window.__t("vivo.en_vivo"); punto.style.color = "green"; };
      ev.onmessage = () => { ultima = Date.now(); document.dispatchEvent(new CustomEvent("datos", {})); };
      ev.onerror = () => { texto.textContent = window.__t("vivo.sin_conexion"); punto.style.color = "orange"; ev.close(); setTimeout(conecta, 3000); };
    }
    try { conecta(); } catch (e) { texto.textContent = window.__t("vivo.conectando"); }
  };
  UI.franja = async function (id) {
    try {
      const r = await fetch("/api/status/test-data");
      if (r.ok && (await r.json()).test_data) document.getElementById(id || "franja-prueba").hidden = false;
    } catch (e) { /* sin sesion */ }
  };
  UI.paleta = function (entradas) {
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        let vieja = document.getElementById("paleta");
        if (vieja) { vieja.remove(); return; }
        const d = document.createElement("div");
        d.id = "paleta";
        d.innerHTML = `<div class="panel"><input type="search" placeholder="${window.__t("ui.paleta_titulo")}" aria-label="${window.__t("ui.paleta_titulo")}"><div></div></div>`;
        document.body.appendChild(d);
        const inp = d.querySelector("input");
        const lista = d.querySelector("div:last-child");
        const pinta = (f) => {
          lista.innerHTML = entradas.filter((x) => !f || x.t.toLowerCase().includes(f)).map((x, i) =>
            `<div><button data-i="${i}">${x.t}</button></div>`).join("");
          lista.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
            const x = entradas.filter((y) => !f || y.t.toLowerCase().includes(f))[Number(b.dataset.i)];
            d.remove();
            window.location.href = x.url;
          }));
        };
        inp.addEventListener("input", () => pinta(inp.value.toLowerCase()));
        pinta("");
        inp.focus();
      }
    });
  };
  UI.modal = function (titulo, cuerpo) {
    const f = document.createElement("div");
    f.className = "modal-fondo";
    f.innerHTML = `<div class="modal" role="dialog" aria-label="${titulo}"><h2>${titulo}</h2><div></div><button>${window.__t("ui.cerrar")}</button></div>`;
    f.querySelector("div div").appendChild(cuerpo);
    f.querySelector("button").addEventListener("click", () => f.remove());
    f.addEventListener("click", (e) => { if (e.target === f) f.remove(); });
    document.body.appendChild(f);
  };
  UI.toast = function (msg) {
    const d = document.createElement("div");
    d.className = "toast";
    d.textContent = msg;
    document.body.appendChild(d);
    setTimeout(() => d.remove(), 4000);
  };
  document.addEventListener("DOMContentLoaded", () => {
    const t = document.getElementById("tema");
    if (t) t.addEventListener("click", () => {
      const a = UI.temaActual();
      UI.aplicaTema(a === "claro" ? "oscuro" : a === "oscuro" ? "sistema" : "claro");
    });
    UI.aplicaTema(UI.temaActual());
  });
})();
