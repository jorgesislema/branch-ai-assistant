// Logica de la pagina demo del sistema de diseno (datos de ejemplo).
function pintaDemo() {
  UI.tarjetaKPI(document.getElementById("k1"), { titulo: window.__t("demo.ingresos"), valor: 12120, unidad: "USD", delta: 8.2, mejorSi: "sube", estado: "verde", serie: [{ mes: "E", valor: 1 }, { mes: "F", valor: 2 }] });
  UI.tarjetaKPI(document.getElementById("k2"), { titulo: window.__t("demo.margen"), valor: -12.4, unidad: "%", delta: -2.1, mejorSi: "sube", estado: "rojo", serie: [] });
  UI.tarjetaKPI(document.getElementById("k3"), { titulo: "CSAT", valor: 4.1, unidad: "1-5", delta: 0.3, mejorSi: "sube", estado: "amarillo", serie: [] });
  const c1 = UI.panel(document.getElementById("p1"), window.__t("resumen.ing_vs_gas"));
  const g1 = document.createElement("div");
  g1.className = "grafico";
  c1.appendChild(g1);
  UI.grafico(g1, { xAxis: { type: "category", data: ["E", "F", "M"] }, yAxis: {}, series: [{ type: "bar", data: [3, 4, 5] }, { type: "line", data: [1, 1, 2] }] });
  const c2 = UI.panel(document.getElementById("p2"), window.__t("gastos.titulo"));
  const g2 = document.createElement("div");
  g2.className = "grafico";
  c2.appendChild(g2);
  UI.grafico(g2, { series: [{ type: "pie", data: [{ value: 3, name: "A" }, { value: 2, name: "B" }] }] });
  UI.tabla(document.getElementById("t1"), ["a", "b"], [{ a: 1, b: 2 }, { a: 3, b: 4 }]);
  document.getElementById("a1").innerHTML = '<div class="alerta">' + window.__t("demo.aviso") + "</div>";
}
document.addEventListener("DOMContentLoaded", () => {
  UI.vivo(document.getElementById("punto"), document.getElementById("estado-vivo"), document.getElementById("hace"));
  UI.paleta([{ t: "Demo", url: "/demo-ui" }, { t: "Cargar", url: "/cargar" }, { t: "Calidad", url: "/calidad" }]);
  document.getElementById("f-suc").addEventListener("change", (e) => UI.emitFiltro("sucursal", e.target.value || null));
  document.getElementById("b-modal").addEventListener("click", () => { const d = document.createElement("div"); d.textContent = "contenido"; UI.modal(window.__t("demo.titulo_modal"), d); });
  document.getElementById("b-toast").addEventListener("click", () => UI.toast(window.__t("demo.listo")));
  setTimeout(() => { const sk = document.getElementById("sk"); if (sk) sk.remove(); }, 500);
  document.addEventListener("idioma", pintaDemo);
  pintaDemo();
  UI.contexto("demo");
});
