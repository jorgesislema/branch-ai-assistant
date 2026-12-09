// Burbuja de chat: globos, historial por usuario, sugerencias, fuente y "Ver consulta".
// Todo texto del usuario, la IA, un manual o el SQL se pone con textContent:
// nunca con innerHTML, para que ningun HTML se ejecute.
(function () {
  let csrfCache = "";
  let control = null;
  let nombreHist = "chat_hist_anon";
  let iaApagada = false;

  function el(id) { return document.getElementById(id); }

  async function csrf(forzar) {
    if (csrfCache && !forzar) return csrfCache;
    csrfCache = "";
    try {
      const r = await fetch("/api/csrf");
      if (r.ok) csrfCache = (await r.json()).csrf || "";
    } catch (e) { /* anon */ }
    return csrfCache;
  }

  async function quienSoy() {
    let u = "anon";
    try {
      const r = await fetch("/api/me");
      if (r.ok) u = (await r.json()).username || "anon";
    } catch (e) { /* anon */ }
    nombreHist = "chat_hist_" + u;
    return u;
  }

  function leeHist() {
    try {
      const h = JSON.parse(sessionStorage.getItem(nombreHist) || "[]");
      return Array.isArray(h) ? h : [];
    } catch (e) { return []; }
  }

  function guardaHist(h) {
    try { sessionStorage.setItem(nombreHist, JSON.stringify(h.slice(-20))); } catch (e) { /* memoria */ }
  }

  function boton(texto, fn) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = texto;
    b.addEventListener("click", fn);
    return b;
  }

  function globo(cont, quien, msg) {
    const d = document.createElement("div");
    d.className = quien === "U" ? "chat-globo-u" : "chat-globo-ia";
    const p = document.createElement("p");
    p.className = "chat-texto";
    p.textContent = (quien === "U" ? "U: " : "IA: ") + String(msg).slice(0, 500);
    d.appendChild(p);
    const t = document.createElement("small");
    t.className = "chat-hora";
    const ahora = new Date();
    t.textContent = String(ahora.getHours()).padStart(2, "0") + ":" + String(ahora.getMinutes()).padStart(2, "0");
    d.appendChild(t);
    cont.appendChild(d);
  }

  function respuesta(cont, j) {
    cont.textContent = "";
    const t = document.createElement("p");
    t.className = "chat-texto";
    t.textContent = String(j.texto || "").slice(0, 2000);
    cont.appendChild(t);
    if (j.ia_apagada && !iaApagada) {
      iaApagada = true;
      pintaEstado();
      const a = document.createElement("p");
      a.className = "chat-aviso";
      a.textContent = window.__t("chat.apagada");
      cont.appendChild(a);
    }
    if (j.fuente) {
      const f = document.createElement("p");
      f.className = "chat-fuente";
      f.textContent = window.__t("chat.fuente") + ": " + j.fuente;
      cont.appendChild(f);
    }
    if (j.sql) {
      const det = document.createElement("details");
      const sum = document.createElement("summary");
      sum.textContent = window.__t("chat.ver");
      const pre = document.createElement("pre");
      pre.textContent = j.sql;
      det.appendChild(sum);
      det.appendChild(pre);
      cont.appendChild(det);
    }
    const cp = boton(window.__t("ui.copiar"), () => {
      const s = String(j.texto || "");
      try {
        if (navigator.clipboard) navigator.clipboard.writeText(s);
        else {
          const ta = document.createElement("textarea");
          ta.value = s;
          document.body.appendChild(ta);
          ta.select();
          document.execCommand("copy");
          ta.remove();
        }
      } catch (e) { /* portapapeles */ }
    });
    cont.appendChild(cp);
    (j.sugerencias || []).forEach((s) => {
      const b = boton(s.slice(0, 80), () => {
        const inp = el("preg");
        if (inp) { inp.value = s; if (window.__ajustaChat) window.__ajustaChat(); envia(); }
      });
      b.className = "chat-sug";
      cont.appendChild(b);
      cont.appendChild(document.createTextNode(" "));
    });
  }

  function pintaEstado() {
    const m = el("chat-ia");
    if (m) m.textContent = iaApagada ? window.__t("chat.apagada_corta") : window.__t("chat.activa");
  }

  function pintaCtx() {
    const c = el("chat-ctx");
    if (!c) return;
    const x = window.__contextoPantalla || {};
    const f = x.filtros || {};
    const partes = [x.pantalla || document.title];
    if (f.suc) partes.push("suc " + (Array.isArray(f.suc) ? f.suc.join(",") : f.suc));
    if (f.desde || f.hasta) partes.push((f.desde || "") + "–" + (f.hasta || ""));
    c.textContent = partes.filter(Boolean).join(" · ");
  }

  function pintaHist() {
    const hh = el("hist");
    if (!hh) return;
    hh.textContent = "";
    leeHist().forEach((x) => {
      globo(hh, "U", x.q);
      globo(hh, "IA", x.a);
    });
  }

  function init() {
    if (el("burbuja")) return;
    const b = document.createElement("button");
    b.id = "burbuja";
    b.className = "chat-boton";
    b.setAttribute("aria-label", window.__t("chat.abrir"));
    const icono = document.createElement("span");
    icono.setAttribute("aria-hidden", "true");
    fetch("/static/icons/chat.svg").then((r) => r.text()).then((s) => {
      if (s) icono.insertAdjacentHTML("afterbegin", s);
      else icono.textContent = "?";
    }).catch(() => { icono.textContent = "?"; });
    b.appendChild(icono);
    document.body.appendChild(b);
    const p = document.createElement("div");
    p.id = "panel-chat";
    p.hidden = true;
    p.className = "chat-panel";
    document.body.appendChild(p);

    const pinta = () => {
      p.textContent = "";
      const caja = document.createElement("div");
      caja.className = "panel";
      const h = document.createElement("h3");
      h.textContent = window.__t("chat.titulo");
      caja.appendChild(h);
      const est = document.createElement("p");
      est.className = "chat-fuente";
      est.id = "chat-ia";
      caja.appendChild(est);
      const ctx = document.createElement("p");
      ctx.className = "chat-fuente";
      ctx.id = "chat-ctx";
      caja.appendChild(ctx);
      const ej = document.createElement("div");
      [window.__t("chat.ej1"), window.__t("chat.ej2")].forEach((t) => {
        ej.appendChild(boton(t, () => { el("preg").value = t; if (window.__ajustaChat) window.__ajustaChat(); envia(); }));
        ej.appendChild(document.createTextNode(" "));
      });
      caja.appendChild(ej);
      const hist = document.createElement("div");
      hist.id = "hist";
      hist.className = "chat-globos";
      caja.appendChild(hist);
      const fila = document.createElement("div");
      fila.className = "chat-entrada";
      const inp = document.createElement("textarea");
      inp.id = "preg";
      inp.rows = 1;
      inp.maxLength = 2000;
      inp.className = "chat-pregunta";
      inp.setAttribute("placeholder", window.__t("chat.pregunta"));
      inp.setAttribute("aria-label", window.__t("chat.pregunta"));
      let componiendo = false;
      inp.addEventListener("compositionstart", () => { componiendo = true; });
      inp.addEventListener("compositionend", () => { componiendo = false; });
      const ajusta = () => {
        inp.style.height = "auto";
        const max = 140;
        const h = Math.min(inp.scrollHeight, max);
        inp.style.height = h + "px";
        inp.style.overflowY = inp.scrollHeight > max ? "auto" : "hidden";
        pintaContador();
      };
      const pintaContador = () => {
        let c = el("chat-cont");
        if (!c) return;
        const n = (inp.value || "").length;
        if (n > 300) {
          c.hidden = false;
          c.textContent = n + " / 2000";
          c.classList.toggle("tope", n >= 2000);
        } else {
          c.hidden = true;
        }
      };
      inp.addEventListener("input", () => {
        if ((inp.value || "").length > 2000) inp.value = inp.value.slice(0, 2000);
        ajusta();
      });
      inp.addEventListener("paste", () => { setTimeout(ajusta, 0); });
      inp.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey && !componiendo) { e.preventDefault(); envia(); }
      });
      fila.appendChild(inp);
      const btnEnv = boton(window.__t("chat.enviar"), envia);
      btnEnv.className = "chat-enviar";
      fila.appendChild(btnEnv);
      caja.appendChild(fila);
      const cont = document.createElement("p");
      cont.id = "chat-cont";
      cont.className = "chat-contador";
      cont.hidden = true;
      caja.appendChild(cont);
      window.__ajustaChat = ajusta;
      caja.appendChild(document.createTextNode(" "));
      caja.appendChild(boton(window.__t("chat.borrar"), () => {
        guardaHist([]);
        el("hist").textContent = "";
        el("resp").textContent = "";
      }));
      const canc = boton(window.__t("chat.cancelar"), () => { if (control) control.abort(); });
      canc.id = "cancela";
      canc.hidden = true;
      caja.appendChild(document.createTextNode(" "));
      caja.appendChild(canc);
      const esc = document.createElement("p");
      esc.id = "escribiendo";
      esc.className = "chat-escribe";
      esc.hidden = true;
      esc.textContent = window.__t("chat.escribiendo");
      caja.appendChild(esc);
      const resp = document.createElement("div");
      resp.id = "resp";
      caja.appendChild(resp);
      p.appendChild(caja);
      b.setAttribute("aria-label", window.__t("chat.abrir"));
      pintaEstado();
      pintaCtx();
      pintaHist();
    };

    document.addEventListener("idioma", pinta);
    pinta();
    quienSoy().then(() => pintaHist());
    b.addEventListener("click", () => { p.hidden = !p.hidden; pintaCtx(); });
  }

  async function envia(reintento) {
    const inp = el("preg");
    const q = (inp && inp.value.trim()) || "";
    if (!q || control) return;
    const hist = el("hist");
    const resp = el("resp");
    const esc = el("escribiendo");
    const canc = el("cancela");
    const ctx = window.__contextoPantalla || {};
    esc.hidden = false;
    canc.hidden = false;
    let r = null;
    let j = {};
    control = new AbortController();
    const fuera = setTimeout(() => control.abort("tiempo"), 65000);
    try {
      const histPrev = leeHist().slice(-4).map((x) => ({ pregunta: String(x.q || "").slice(0, 500), respuesta: String(x.a || "").slice(0, 500) }));
      const cuerpo = {
        pregunta: q,
        pantalla: ctx.pantalla || document.title,
        contexto: ctx,
        filtros: ctx.filtros || {},
        kpis_visibles: ctx.kpis || {},
        idioma: document.documentElement.lang === "en" ? "en" : "es",
        historial: histPrev,
      };
      r = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": await csrf() },
        body: JSON.stringify(cuerpo),
        signal: control.signal,
      });
      if (r.status === 403 && !reintento) {
        r = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": await csrf(true) },
          body: JSON.stringify(cuerpo),
          signal: control.signal,
        });
      }
      j = await r.json().catch(() => ({}));
    } catch (e) {
      j = { error: (e && e.name === "AbortError") ? "tiempo" : "red" };
    } finally {
      clearTimeout(fuera);
      control = null;
      esc.hidden = true;
      canc.hidden = true;
    }
    if (!r || !r.ok) {
      const est = r ? r.status : 0;
      const d = document.createElement("div");
      if (est === 401) {
        d.textContent = window.__t("chat.expiro") + " ";
        d.appendChild(boton(window.__t("chat.reintentar"), () => envia(true)));
      } else if (est === 429) {
        d.textContent = window.__t("chat.limite");
      } else if (j.error === "tiempo") {
        d.textContent = window.__t("chat.tiempo") + " ";
        d.appendChild(boton(window.__t("chat.reintentar"), () => envia(true)));
      } else {
        d.textContent = (j.detail || window.__t("chat.error")) + " ";
        d.appendChild(boton(window.__t("chat.reintentar"), () => envia(true)));
      }
      resp.textContent = "";
      resp.appendChild(d);
      return;
    }
    const h = leeHist();
    h.push({ q, a: j.texto || j.detail || window.__t("chat.error") });
    guardaHist(h);
    pintaHist();
    respuesta(resp, j);
    inp.value = "";
    inp.style.height = "auto";
    const c0 = el("chat-cont");
    if (c0) c0.hidden = true;
    if (window.__ajustaChat) { /* vuelve a 1 linea */ }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
