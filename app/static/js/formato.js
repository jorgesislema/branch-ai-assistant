// Formato único del programa con Intl (Tarea 24A). Lo usan pantallas y ECharts.
(function () {
  const F = {};
  window.Formato = F;
  function lang(v) {
    return (v || document.documentElement.lang) === "en" ? "en" : "es";
  }
  function loc(l) {
    return l === "en" ? "en-US" : "es-EC";
  }
  F.moneda = function (v, l) {
    if (v === null || v === undefined || (typeof v === "number" && isNaN(v))) return "—";
    l = lang(l);
    let s = new Intl.NumberFormat(loc(l), { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(v);
    if (s.indexOf("$-") === 0) s = "-$" + s.slice(2);
    return s;
  };
  F.compacto = function (v, l) {
    if (v === null || v === undefined || (typeof v === "number" && isNaN(v))) return "—";
    l = lang(l);
    const a = Math.abs(v);
    const signo = v < 0 ? "-" : "";
    const f = (n, d) => {
      let s = new Intl.NumberFormat(loc(l), { maximumFractionDigits: d, minimumFractionDigits: 0 }).format(n);
      if (l === "es") { const i = s.lastIndexOf("."); if (i >= 0) s = s.slice(0, i) + "," + s.slice(i + 1); }
      if (s[0] === "-") s = s.slice(1);
      return s;
    };
    if (l === "en") {
      if (a >= 1e6) return signo + "$" + f(a / 1e6, 1) + "M";
      if (a >= 1e3) return signo + "$" + f(a / 1e3, 0) + "K";
      return F.moneda(v, l);
    }
    if (a >= 1e6) return signo + "$" + f(a / 1e6, 1) + (l === "en" ? "M" : " M");
    if (a >= 1e3) return signo + "$" + f(a / 1e3, 0) + " mil";
    return F.moneda(v, l);
  };
  F.porcentaje = function (v, l) {
    if (v === null || v === undefined || (typeof v === "number" && isNaN(v))) return "—";
    l = lang(l);
    const n = new Intl.NumberFormat(loc(l), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(v);
    return l === "en" ? n + "%" : n + " %";
  };
  F.fecha = function (iso, l) {
    if (!iso) return "—";
    l = lang(l);
    const d = new Date(String(iso).slice(0, 10) + "T00:00:00");
    if (isNaN(d)) return "—";
    if (l === "en") {
      const M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
      return M[d.getMonth()] + " " + String(d.getDate()).padStart(2, "0") + ", " + d.getFullYear();
    }
    const M = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
    return String(d.getDate()).padStart(2, "0") + " " + M[d.getMonth()] + " " + d.getFullYear();
  };
  F.mesCorto = function (ym, l) {
    if (!ym || ym.length < 7) return "—";
    l = lang(l);
    const yy = ym.slice(2, 4);
    const m = Number(ym.slice(5, 7));
    if (l === "en") {
      const M = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
      return (M[m] || "") + " " + yy;
    }
    const M = ["", "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
    return (M[m] || "") + " " + yy;
  };
  F.cambio = function (delta, mejorSi, l) {
    l = lang(l);
    if (delta === null || delta === undefined || (typeof delta === "number" && isNaN(delta))) return { flecha: "", bueno: null, texto: "—" };
    const sube = delta > 0, baja = delta < 0;
    const n = new Intl.NumberFormat(loc(l), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(Math.abs(delta));
    let bueno = null;
    if (mejorSi === "sube") bueno = sube ? true : baja ? false : null;
    else if (mejorSi === "baja") bueno = baja ? true : sube ? false : null;
    return { flecha: sube ? "▲" : baja ? "▼" : "●", bueno: bueno, texto: (sube ? "+" : baja ? "-" : "") + n + (l === "en" ? "%" : " %") };
  };
})();
