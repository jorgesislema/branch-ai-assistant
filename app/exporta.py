"""Exportacion de informes: un solo modelo a Excel, Word y PDF."""
import io
from copy import copy
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def protege(texto: str) -> str:
    """Contra inyeccion de formulas: apóstrofo inicial, sin macros nunca."""
    if isinstance(texto, str) and texto[:1] in ("=", "+", "-", "@"):
        import re as _re
        if not _re.match(r"^[+-]?\d+(\.\d+)?$", texto) and not _re.match(r"^\+\d[\d\s-]{6,}$", texto):
            return "'" + texto
    return texto


def _hoja_segura(libro, nombre: str):
    base = "".join(c for c in nombre if c.isalnum() or c in " _-")[:31] or "Hoja"
    n, cand = 1, base
    while cand in libro.sheetnames:
        n += 1
        cand = (base[:28] + str(n)) if len(base) > 28 else f"{base} {n}"
    return libro.create_sheet(cand)


def tabla_excel(hoja, titulo: str | None, columnas: list, filas: list, tipos: dict | None = None):
    """Títulos con estilo, anchos, congelado, filtros, formatos y antídoto de fórmulas."""
    tipos = tipos or {}
    base = 1
    if titulo:
        hoja.append([titulo])
        hoja["A1"].font = Font(bold=True, size=13)
        base = 2
    hoja.append(columnas)
    for c in hoja[base]:
        c.font = Font(bold=True, color="FFFFFFFF")
        c.fill = PatternFill("solid", fgColor="FF3A3A3F")
        c.alignment = Alignment(horizontal="center")
    for r in filas:
        hoja.append([protege(v) if isinstance(v, str) else v for v in r])
    for idx, col in enumerate(columnas, 1):
        letra = get_column_letter(idx)
        ancho = max([len(str(col))] + [len(str(hoja.cell(row=i, column=idx).value or "")) for i in range(base + 1, min(hoja.max_row + 1, base + 101))])
        hoja.column_dimensions[letra].width = min(max(ancho + 2, 12), 40)
        tipo = tipos.get(col, "")
        for i in range(base + 1, hoja.max_row + 1):
            c = hoja.cell(row=i, column=idx)
            if isinstance(c.value, str) and c.value.startswith("'"):
                continue
            if tipo == "integer":
                c.number_format = "#,##0"
            elif tipo == "id_text":
                # documento (cedula, RUC): texto para que Excel no quite el cero
                c.number_format = "@"
            elif tipo == "number":
                c.number_format = "#,##0.00"
            elif tipo in ("date",):
                c.number_format = "yyyy-mm-dd"
            elif tipo in ("datetime",):
                c.number_format = "yyyy-mm-dd hh:mm"
            elif col in ("monto", "total", "subtotal", "iva", "precio", "valor"):
                c.number_format = '"$"#,##0.00'
            elif col in ("estado", "semaforo"):
                v = str(c.value or "").lower()
                if v in ("verde", "aprobado", "ok"):
                    c.fill = PatternFill("solid", fgColor="FFC6EFCE")
                elif v in ("amarillo", "ambar", "borrador", "pendiente"):
                    c.fill = PatternFill("solid", fgColor="FFFFEB9C")
                elif v in ("rojo", "rechazado", "vencida"):
                    c.fill = PatternFill("solid", fgColor="FFFFC7CE")
    hoja.freeze_panes = f"A{base + 1}"
    hoja.auto_filter.ref = f"A{base}:{get_column_letter(len(columnas))}{hoja.max_row}"
    # sin macros: openpyxl no escribe macros en .xlsx
    for fila in hoja.iter_rows():
        for c in fila:
            if isinstance(c.value, str) and c.value[:1] in ("=", "+", "-", "@") and not c.value.startswith("'"):
                c.value = "'" + c.value


def a_excel(modelo: dict, destino: Path, contratos: dict | None = None) -> Path:
    libro = Workbook()
    libro.remove(libro.active)
    res = _hoja_segura(libro, "Resumen")
    res.append(["Informe", modelo["titulo"]])
    res.append(["Fecha", modelo["fecha"]])
    res.append(["Versión", str(modelo.get("version", 1))])
    res.append(["Autor", modelo.get("autor", "")])
    res.append(["Aprobador", modelo.get("aprobador") or ""])
    res.append(["Huella sha256", modelo.get("sha", "")])
    res.column_dimensions["A"].width = 18
    res.column_dimensions["B"].width = 60
    for sec in modelo["secciones"]:
        for t in sec.get("tablas", []):
            hoja = _hoja_segura(libro, t["titulo"])
            tabla_excel(hoja, t["titulo"], t["columnas"], t["filas"], t.get("tipos"))
            if t.get("grafico_barras"):
                col, datos = t["grafico_barras"]
                ch = BarChart()
                ch.add_data(Reference(hoja, min_col=col, min_row=3, max_row=hoja.max_row))
                ch.set_categories(Reference(hoja, min_col=1, min_row=3, max_row=hoja.max_row))
                hoja.add_chart(ch, "H2")
    if contratos:
        hoja = _hoja_segura(libro, "Contrato")
        filas = []
        for tabla, spec in contratos.items():
            for c in spec["columns"]:
                filas.append([tabla, c["name"], c["type"], "sí" if c.get("required") else "no", c.get("classification", "")])
        tabla_excel(hoja, "Contrato de datos", ["tabla", "columna", "tipo", "obligatoria", "clasificación"], filas, {})
    libro.save(destino)
    return destino


def a_word(modelo: dict, destino: Path) -> Path:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    doc = Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(modelo["titulo"])
    r.bold = True
    r.font.size = Pt(22)
    doc.add_paragraph(f'Fecha: {modelo["fecha"]} · Versión {modelo.get("version", 1)} · Autor: {modelo.get("autor", "")} · Aprobador: {modelo.get("aprobador") or "—"}')
    doc.add_paragraph(f'Huella sha256: {modelo.get("sha", "")}')
    doc.add_heading("Índice", level=1)
    for sec in modelo["secciones"]:
        doc.add_paragraph(sec["titulo"], style="List Number")
    for sec in modelo["secciones"]:
        doc.add_heading(sec["titulo"], level=1)
        for par in sec.get("texto", "").split("\n\n"):
            if par.strip():
                doc.add_paragraph(par.strip())
        for t in sec.get("tablas", []):
            doc.add_heading(t["titulo"], level=2)
            tabla = doc.add_table(rows=1 + len(t["filas"]), cols=len(t["columnas"]))
            tabla.style = "Table Grid"
            for i, col in enumerate(t["columnas"]):
                celda = tabla.rows[0].cells[i]
                celda.text = str(col)
                for par in celda.paragraphs:
                    for rr in par.runs:
                        rr.bold = True
                from docx.oxml import OxmlElement
                shd = OxmlElement("w:shd")
                shd.set(qn("w:fill"), "D9D9D9")
                celda._tc.get_or_add_tcPr().append(shd)
            for fi, fila in enumerate(t["filas"], 1):
                for i, v in enumerate(fila):
                    tabla.rows[fi].cells[i].text = "" if v is None else str(v)
        for img in sec.get("imagenes", []):
            if Path(img).exists():
                doc.add_picture(str(img), width=Pt(400))
    sec0 = doc.sections[0]
    pie = sec0.footer.paragraphs[0]
    pie.alignment = WD_ALIGN_PARAGRAPH.CENTER
    from docx.oxml import OxmlElement
    r = pie.add_run()
    r._r.append(OxmlElement("w:fldChar"))
    r._r[-1].set(qn("w:fldCharType"), "begin")
    r2 = pie.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    r2._r.append(instr)
    r3 = pie.add_run()
    r3._r.append(OxmlElement("w:fldChar"))
    r3._r[-1].set(qn("w:fldCharType"), "end")
    cab = sec0.header.paragraphs[0]
    cab.text = modelo["titulo"]
    doc.save(destino)
    return destino


def a_pdf(modelo: dict, destino: Path) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, PageBreak, Paragraph, Spacer, Table, TableStyle
    from reportlab.platypus.doctemplate import BaseDocTemplate, PageTemplate
    from reportlab.platypus.frames import Frame
    estilos = getSampleStyleSheet()
    normal = ParagraphStyle("normal", parent=estilos["Normal"], fontName="Helvetica", fontSize=10, leading=13)
    h1 = ParagraphStyle("h1", parent=estilos["Heading1"], fontName="Helvetica-Bold", fontSize=16, textColor=colors.HexColor("#1b1b1e"))
    h2 = ParagraphStyle("h2", parent=estilos["Heading2"], fontName="Helvetica-Bold", fontSize=13)

    def esc(s):
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def pie(pag, doc):
        pag.saveState()
        pag.setFont("Helvetica", 9)
        pag.drawCentredString(A4[0] / 2, 1.2 * cm, f'Página {doc.page} de {doc.page}')
        pag.drawString(1.5 * cm, 1.2 * cm, modelo["titulo"][:60])
        pag.restoreState()

    doc = BaseDocTemplate(str(destino), pagesize=A4)
    marco = Frame(1.5 * cm, 2 * cm, A4[0] - 3 * cm, A4[1] - 4 * cm)
    doc.addPageTemplates([PageTemplate(id="todas", frames=[marco], onPage=pie)])
    historia = [Paragraph(esc(modelo["titulo"]), h1),
                Paragraph(esc(f'Fecha: {modelo["fecha"]} · Versión {modelo.get("version", 1)} · Autor: {modelo.get("autor", "")} · Aprobador: {modelo.get("aprobador") or "—"}'), normal),
                Paragraph(esc(f'Huella sha256: {modelo.get("sha", "")}'), normal), Spacer(1, 12),
                Paragraph("Índice", h2)]
    for sec in modelo["secciones"]:
        historia.append(Paragraph(esc(sec["titulo"]), normal))
    for sec in modelo["secciones"]:
        historia.append(PageBreak())
        historia.append(Paragraph(esc(sec["titulo"]), h1))
        for par in sec.get("texto", "").split("\n\n"):
            if par.strip():
                historia.append(Paragraph(esc(par.strip()), normal))
                historia.append(Spacer(1, 6))
        for t in sec.get("tablas", []):
            historia.append(Paragraph(esc(t["titulo"]), h2))
            datos = [[esc(c) for c in t["columnas"]]] + [[esc(v if v is not None else "") for v in f] for f in t["filas"][:60]]
            anchos = max(2, A4[0] - 3 * cm)
            tabla = Table(datos, colWidths=[anchos / len(t["columnas"])] * len(t["columnas"]), repeatRows=1)
            tabla.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9D9D9")),
                                       ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                                       ("FONTSIZE", (0, 0), (-1, -1), 8)]))
            historia.append(tabla)
            historia.append(Spacer(1, 8))
        for img in sec.get("imagenes", []):
            if Path(img).exists():
                historia.append(Image(str(img), width=14 * cm, height=7 * cm))
    doc.build(historia)
    return destino


def modelo_desde_informe(paquete: dict, texto: str, titulo: str, autor: str, aprobador: str | None,
                         sha: str, version_int: int, imagenes: list[str]) -> dict:
    """El mismo modelo alimenta Excel, Word y PDF."""
    kpis = paquete.get("kpis", {})
    filas_kpi = [[k, (v or {}).get("value"), (v or {}).get("unit", ""), (v or {}).get("prev_value"),
                  (v or {}).get("status", "")] for k, v in kpis.items() if isinstance(v, dict)]
    hals = paquete.get("auditoria", {}).get("hallazgos", [])
    filas_hal = [[h.get("clave", ""), h.get("gravedad", ""), (h.get("resumen") or "")[:120]] for h in hals]
    cal = paquete.get("calidad", {})
    filas_cal = [[t, (v or {}).get("nota"), "; ".join((v or {}).get("problemas", [])[:2])] for t, v in cal.items()]
    secs = [{"titulo": "Resumen ejecutivo", "texto": texto.split("\n\n")[0] if texto else "",
             "tablas": ([{"titulo": "KPIs", "columnas": ["kpi", "valor", "unidad", "antes", "estado"],
                          "filas": filas_kpi, "tipos": {}, "grafico_barras": (2, True)}] if filas_kpi else [])},
            {"titulo": "Hallazgos", "texto": "",
             "tablas": ([{"titulo": "Hallazgos", "columnas": ["clave", "gravedad", "resumen"],
                          "filas": filas_hal, "tipos": {}}] if filas_hal else [])},
            {"titulo": "Anexo de calidad", "texto": "",
             "tablas": ([{"titulo": "Calidad", "columnas": ["tabla", "nota", "problemas"],
                          "filas": filas_cal, "tipos": {}}] if filas_cal else []),
             "imagenes": imagenes}]
    return {"titulo": titulo, "fecha": paquete.get("generado", "")[:10], "version": version_int,
            "autor": autor, "aprobador": aprobador, "sha": sha, "secciones": secs}
