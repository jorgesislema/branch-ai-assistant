// Pantalla Gobierno de IA: estado, uso, controles OWASP/NIST y llamadas sin contenido.
document.addEventListener("DOMContentLoaded", async () => {
  const r = await (await fetch("/api/ia/gobierno")).json().catch(() => null);
  if (!r) return;
  document.getElementById("estado").innerHTML = `<div class="panel"><h3>IA</h3><div>Estado: ${r.enabled ? "activada" : "desactivada"} · Modelo: ${r.modelo || "—"}</div></div>`;
  const u = document.getElementById("uso");
  const cu = UI.panel(u, "Uso por usuario y día");
  cu.innerHTML = r.uso_por_usuario_dia.map((x) => `<div>${x.dia} · ${x.username} · ${x.llamadas} llamadas · ${x.ocultos || 0} ocultos</div>`).join("") || "—";
  const c = document.getElementById("controles");
  const cc = UI.panel(c, "Controles");
  cc.innerHTML = r.controles.map((x) => `<div>${x.control} · OWASP: ${x.owasp} · NIST: ${x.nist}</div>`).join("");
  const l = document.getElementById("llamadas");
  const cl = UI.panel(l, "Últimas llamadas (sin contenido)");
  cl.innerHTML = r.ultimas_llamadas.map((x) => `<div>${x.ts} · ${x.username} · ${x.purpose} · ${x.model} · in ${x.input_chars} / out ${x.output_chars} · ocultos ${x.masked_items} · ${x.status}</div>`).join("") || "—";
});
