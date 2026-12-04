"""Informes con IA: paquete de hechos verificado, texto de la IA y aprobacion humana."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from app.config import settings

VERSION_INFORME = "v1"
COL_FONDO, COL_TEXTO, COL_ACENTO, COL_OK, COL_AVISO, COL_MAL = (
    "#f4f4f5", "#1b1b1e", "#3a3a3f", "#15803d", "#b45309", "#b91c1c")


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _asegura_columnas(conn) -> None:
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(report_log)").fetchall()}
        if "hechos_sha" not in cols:
            conn.execute("ALTER TABLE report_log ADD COLUMN hechos_sha TEXT")
            conn.commit()
    except Exception:
        pass


def _dir_informe(rid: int) -> Path:
    d = Path(settings.report_dir) / f"REP-{rid:05d}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def armar_paquete(conn, tipo: str, filtros: dict) -> dict:
    """Hechos agregados sin PII: KPIs, comparaciones, calidad y auditoria."""
    from app import auditor as _aud
    from app import eda as _eda
    from app.contracts import load_contracts
    from app.kpis import DEFINICIONES, kpi
    suc = filtros.get("sucursales") or [r[0] for r in conn.execute("SELECT id_sucursal FROM sucursales")]
    desde = filtros.get("desde", "2027-01-01")
    hasta = filtros.get("hasta", "2027-12-31")
    ids = ["ingresos_subtotal", "gastos_totales", "utilidad_operativa", "margen_operativo_pct",
           "disponibilidad_pct", "satisfaccion_promedio", "horas_parado", "reclamos_recibidos",
           "tasa_resolucion_pct", "tiempo_medio_resolucion", "ausentismo_pct"]
    kpis = {}
    for kid in ids:
        try:
            kpis[kid] = kpi(conn, kid, desde, hasta, suc)
        except KeyError:
            continue
    cal = {}
    for t in load_contracts():
        try:
            q = _eda.quality_score(conn, t, suc if any(c == "id_sucursal" for c in [x["name"] for x in load_contracts()[t]["columns"]]) else None)
            cal[t] = {"nota": q["nota"], "problemas": q["problemas"][:5]}
        except Exception:
            pass
    hals = _aud.evaluar(conn, ref=hasta[:10])
    por_grav = {}
    for h in hals:
        por_grav[h["gravedad"]] = por_grav.get(h["gravedad"], 0) + 1
    paquete = {"tipo": tipo, "filtros": {"sucursales": suc, "desde": desde, "hasta": hasta},
               "generado": _ahora(), "version": VERSION_INFORME,
               "kpis": kpis, "calidad": cal,
               "auditoria": {"total": len(hals), "por_gravedad": por_grav,
                             "hallazgos": [{"clave": h["clave"], "regla": h["regla"], "gravedad": h["gravedad"], "resumen": h["resumen"]} for h in hals[:30]]}}
    return paquete


def huella(paquete: dict) -> str:
    return hashlib.sha256(json.dumps(paquete, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def numeros_paquete(paquete: dict) -> list:
    out = []

    def rec(x):
        if isinstance(x, bool):
            return
        if isinstance(x, (int, float)):
            out.append(float(x))
        elif isinstance(x, dict):
            for v in x.values():
                rec(v)
        elif isinstance(x, list):
            for v in x:
                rec(v)
    rec(paquete)
    return out


def graficos(conn, paquete: dict, destino: Path) -> list[str]:
    """Graficos matplotlib con los colores del tema. Devuelve rutas relativas."""
    plt.rcParams.update({"figure.facecolor": COL_FONDO, "axes.facecolor": "#ffffff",
                         "text.color": COL_TEXTO, "axes.labelcolor": COL_TEXTO,
                         "xtick.color": COL_TEXTO, "ytick.color": COL_TEXTO})
    hechos = []
    k = paquete["kpis"].get("ingresos_subtotal", {})
    trend = k.get("trend", []) if isinstance(k, dict) else []
    if trend:
        fig, ax = plt.subplots(figsize=(8, 3.5))
        ax.bar([p["mes"] for p in trend], [p["valor"] or 0 for p in trend], color=COL_ACENTO)
        ax.set_title("Ingresos por mes (USD)")
        fig.autofmt_xdate(rotation=30)
        fig.tight_layout()
        fig.savefig(destino / "ingresos.png", dpi=100)
        plt.close(fig)
        hechos.append("ingresos.png")
    g = [paquete["kpis"].get(x, {}) for x in ("gastos_servicios_basicos", "gastos_mantenimiento", "gastos_insumos", "gastos_nomina", "compensaciones_clientes")]
    vals = [(x.get("value") or 0) for x in g if isinstance(x, dict)]
    if any(vals):
        fig, ax = plt.subplots(figsize=(5, 3.5))
        ax.pie(vals, labels=["básicos", "mantenimiento", "insumos", "nómina", "compensaciones"], autopct="%1.0f%%")
        ax.set_title("Gastos por tipo")
        fig.tight_layout()
        fig.savefig(destino / "gastos.png", dpi=100)
        plt.close(fig)
        hechos.append("gastos.png")
    return hechos


PLANTILLAS = {
    "carga": {"titulo": "Informe de carga de datos",
              "secciones": ["Resumen ejecutivo", "Hallazgos", "Riesgos", "Recomendaciones", "Anexo de calidad de datos"]},
    "mensual": {"titulo": "Informe mensual por sucursal",
                "secciones": ["Resumen ejecutivo", "Hallazgos", "Riesgos", "Recomendaciones", "Anexo de calidad de datos"]},
    "auditoria": {"titulo": "Informe de auditoría",
                  "secciones": ["Resumen ejecutivo", "Hallazgos", "Riesgos", "Recomendaciones", "Anexo de calidad de datos"]},
}


def redacta(conn, paquete: dict, usuario: str, sistema: str, version: str) -> dict:
    """Pide a la IA SOLO texto sobre el paquete de hechos. Las cifras se verifican."""
    from app import ai_gateway as _g
    instr = ("Redacta con estas secciones: " + ", ".join(PLANTILLAS[paquete["tipo"]]["secciones"]) +
             ". Solo texto, sin tablas ni gráficos (los pone el servidor). "
             "Usa solo las cifras del paquete; si falta algo, dilo.")
    r = _g.ask(conn, usuario, "informe", instr, json.dumps(paquete, ensure_ascii=False)[:10000],
               cifras=numeros_paquete(paquete), sistema=sistema, version=version)
    return r


def guarda_texto(rid: int, titulo: str, texto: str, paquete: dict, sha: str, graficos_n: list,
                autor: str, aprobador: str | None, version_int: int) -> Path:
    d = _dir_informe(rid)
    (d / "paquete.json").write_text(json.dumps(paquete, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "texto.md").write_text(texto, encoding="utf-8")
    portada = f"# {titulo}\n\nFecha: {paquete['generado'][:10]} · Versión {version_int} · Autor: {autor} · Aprobador: {aprobador or '—'}\n\n## Índice\n\n" + "\n".join(f"- {s}" for s in PLANTILLAS[paquete["tipo"]]["secciones"]) + "\n\n"
    tablas = "\n\n## Cifras exactas (calculadas, no por la IA)\n\n"
    for kid, k in paquete["kpis"].items():
        if isinstance(k, dict) and k.get("value") is not None:
            tablas += f"- {kid}: {k['value']} {k.get('unit', '')} (antes: {k.get('prev_value')})\n"
    imagenes = "".join(f"\n![{g}]({g})\n" for g in graficos_n)
    pie = f"\n\n---\nPie: {paquete['generado'][:10]} · {VERSION_INFORME} · {autor} · {aprobador or '—'} · sha256 {sha}\n"
    (d / "informe.md").write_text(portada + texto + imagenes + tablas + pie, encoding="utf-8")
    return d / "informe.md"
