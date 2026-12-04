// Sistema de diseno: tema, tarjetas, paneles, tablas, ECharts, filtros y paleta.
(function () {
  const UI = {};
  window.UI = UI;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  UI.temaActual = function () {
    return document.documentElement.dataset.tema || localStorage.getItem("tema") || "sistema";
  };
  UI.aplicaTema = function (t) {
    if (t === "sistema") delete document.documentElement.dataset.tema;
    else document.documentElement.dataset.tema = t === "oscuro" ? "oscuro" : "claro";
    localStorage.setItem("tema", t);
    document.dispatchEvent(new CustomEvent("tema", { detail: t }));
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
    return `<span class="semaforo ${m[2]}" role="img" aria-label="${window.__t(m[1])}">${m[0]} ${window.__t(m[1])}</span>`;
  };
  UI.tarjetaKPI = function (el, d) {
    const flecha = d.delta === null || d.delta === undefined ? "" :
      `<span class="${d.delta >= 0 ? "kpi-delta-subio" : "kpi-delta-bajo"}" aria-label="${d.delta}%">${d.delta >= 0 ? "▲" : "▼"} ${d.delta}% ${window.__t("ui.delta_antes")}</span>`;
    el.innerHTML = `<div class="tarjeta"><h3>${d.titulo}</h3>` +
      `<div class="kpi-valor">${UI.formato(d.valor, d.unidad)}</div>` +
      `<div>${flecha} ${UI.semaforo(d.estado)}</div><div class="mini"></div></div>`;
    if (window.echarts && d.serie && d.serie.length && !reduce) {
      const mini = el.querySelector(".mini");
      const g = window.echarts.init(mini, null, { renderer: "svg" });
      g.setOption(Object.assign(UI.echartsTema(), { xAxis: { type: "category", data: d.serie.map((p) => p.mes), show: false }, yAxis: { type: "value", show: false }, series: [{ type: "line", data: d.serie.map((p) => p.valor), showSymbol: false }] }));
    }
  };
  UI.panel = function (el, titulo) {
    el.innerHTML = `<div class="panel"><h3>${titulo}</h3>` +
      `<div><button data-a="tabla">${window.__t("ui.ver_tabla")}</button> ` +
      `<button data-a="img">${window.__t("ui.exportar_img")}</button> ` +
      `<button data-a="datos">${window.__t("ui.exportar_datos")}</button> ` +
      `<button data-a="exp">${window.__t("ui.explicame")}</button></div>` +
      `<div class="cuerpo"></div><div class="alt" hidden></div></div>`;
    return el.querySelector(".cuerpo");
  };
  UI.grafico = function (el, opcion, filasTabla) {
    if (!window.echarts) { el.innerHTML = `<p class="vacio">${window.__t("ui.sin_datos")}</p>`; return null; }
    const g = window.echarts.init(el, null, { renderer: "svg" });
    const base = Object.assign(UI.echartsTema(), opcion);
    if (reduce) base.animationDuration = 0;
    g.setOption(base);
    el._tablaAlt = filasTabla || [];
    return g;
  };
  UI.tabla = function (el, columnas, filas) {
    let ord = 0, dir = 1, q = "", pag = 0;
    const POR = 10;
    function pinta() {
      let fs = filas.filter((r) => !q || columnas.some((c) => String(r[c]).toLowerCase().includes(q)));
      fs = fs.slice().sort((a, b) => (String(a[columnas[ord]]) < String(b[columnas[ord]]) ? -dir : dir));
      const tot = Math.max(1, Math.ceil(fs.length / POR));
      pag = Math.min(pag, tot - 1);
      const vis = fs.slice(pag * POR, pag * POR + POR);
      el.innerHTML = `<input type="search" placeholder="${window.__t("ui.buscar")}" aria-label="${window.__t("ui.buscar")}">` +
        `<table class="datos"><thead><tr>${columnas.map((c, i) => `<th><button data-i="${i}">${c}</button></th>`).join("")}</tr></thead>` +
        `<tbody>${vis.map((r) => `<tr>${columnas.map((c) => `<td>${r[c]}</td>`).join("")}</tr>`).join("")}</tbody></table>` +
        `<div><button data-p="-1">‹</button> ${pag + 1}/${tot} <button data-p="1">›</button> ` +
        `<button data-x="1">${window.__t("ui.exportar_datos")}</button></div>`;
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
        const csv = [columnas.join(",")].concat(fs.map((r) => columnas.map((c) => JSON.stringify(r[c] ?? "")).join(","))).join("\n");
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
