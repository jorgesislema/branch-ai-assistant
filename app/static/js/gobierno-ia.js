// Pantalla Gobierno de IA: estado, uso, controles OWASP/NIST y llamadas sin contenido.
document.addEventListener("DOMContentLoaded", async () => {
  const r = await (await fetch("/api/ia/gobierno")).json().catch(() => null);
  if (!r) return;
  document.getElementById("estado").innerHTML = `<div class="panel"><h3>IA</h3><div>${window.__t("gobiernoia.estado")}: ${r.enabled ? window.__t("gobiernoia.activada") : window.__t("gobiernoia.desactivada")} · ${window.__t("gobiernoia.modelo")}: ${r.modelo || "—"}</div></div>`;
  const u = document.getElementById("uso");
  const cu = UI.panel(u, window.__t("gobiernoia.uso"));
  cu.innerHTML = r.uso_por_usuario_dia.map((x) => `<div>${x.dia} · ${x.username} · ${x.llamadas} ${window.__t("gobiernoia.llamadas_n")} · ${x.ocultos || 0} ${window.__t("gobiernoia.ocultos")}</div>`).join("") || "—";
  const c = document.getElementById("controles");
  const cc = UI.panel(c, window.__t("gobiernoia.controles"));
  cc.innerHTML = r.controles.map((x) => `<div>${x.control} · OWASP: ${x.owasp} · NIST: ${x.nist}</div>`).join("");
  const l = document.getElementById("llamadas");
  const cl = UI.panel(l, window.__t("gobiernoia.llamadas"));
  cl.innerHTML = r.ultimas_llamadas.map((x) => `<div>${x.ts} · ${x.username} · ${x.purpose} · ${x.model} · in ${x.input_chars} / out ${x.output_chars} · ocultos ${x.masked_items} · ${x.status}</div>`).join("") || "—";
  UI.contexto("gobierno-ia");
});
