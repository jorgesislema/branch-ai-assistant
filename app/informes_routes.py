"""Informes: borrador con IA, revision humana, aprobacion y exportacion controlada."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.audit import registra
from app.auth_routes import get_db, require_csrf, require_login
from app.chat_routes import prompt_actual
from app.informes import PLANTILLAS, _asegura_columnas, _dir_informe, armar_paquete, guarda_texto, graficos, huella, redacta

router = APIRouter()


class Nuevo(BaseModel):
    tipo: str = "mensual"
    titulo: str = ""
    filtros: dict = {}


def _lee_texto(rid: int) -> str:
    p = _dir_informe(rid) / "texto.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


@router.post("/api/informes")
def crea(datos: Nuevo, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    if user["role"] not in ("admin", "gerente", "analista"):
        raise HTTPException(403, "No tienes permiso")
    if datos.tipo not in PLANTILLAS:
        raise HTTPException(400, "Plantilla desconocida")
    _asegura_columnas(conn)
    from datetime import datetime, timezone
    cur = conn.execute("INSERT INTO report_log (ts, username, title, status, path) VALUES (?,?,?, 'borrador', '')",
                       (datetime.now(timezone.utc).isoformat(), user["username"], datos.titulo or PLANTILLAS[datos.tipo]["titulo"]))
    rid = int(cur.lastrowid)
    paquete = armar_paquete(conn, datos.tipo, datos.filtros or {})
    sha = huella(paquete)
    version, sistema = prompt_actual()
    r = redacta(conn, paquete, user["username"], sistema, version)
    d = _dir_informe(rid)
    imgs = graficos(conn, paquete, d)
    guarda_texto(rid, datos.titulo or PLANTILLAS[datos.tipo]["titulo"], r["texto"], paquete, sha, imgs, user["username"], None, 1)
    conn.execute("UPDATE report_log SET path=?, hechos_sha=? WHERE id=?", (str(d), sha, rid))
    conn.commit()
    registra(conn, user["username"], "informe_creado", str(rid), datos.tipo, "")
    return {"id": rid, "hechos_sha": sha, "version_prompt": version}


@router.get("/api/informes")
def lista(user: dict = Depends(require_login), conn=Depends(get_db)):
    _asegura_columnas(conn)
    filas = conn.execute("SELECT id, ts, username, title, status, approved_by, hechos_sha FROM report_log ORDER BY id DESC").fetchall()
    return {"informes": [dict(r) for r in filas]}


@router.get("/api/informes/{rid}")
def detalle(rid: int, user: dict = Depends(require_login), conn=Depends(get_db)):
    _asegura_columnas(conn)
    fila = conn.execute("SELECT * FROM report_log WHERE id=?", (rid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    return {**dict(fila), "texto": _lee_texto(rid)}


class Edita(BaseModel):
    texto: str


class Destinos(BaseModel):
    destinatarios: list[str] = []


@router.put("/api/informes/{rid}")
def edita(rid: int, datos: Edita, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    fila = conn.execute("SELECT * FROM report_log WHERE id=?", (rid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    if fila["status"] != "borrador":
        raise HTTPException(400, "Solo se edita un borrador")
    if user["role"] not in ("admin", "gerente") and user["username"] != fila["username"]:
        raise HTTPException(403, "No tienes permiso")
    (_dir_informe(rid) / "texto.md").write_text(datos.texto, encoding="utf-8")
    registra(conn, user["username"], "informe_editado", str(rid), "", "")
    conn.commit()
    return {"ok": True}


@router.post("/api/informes/{rid}/regenerar")
def regenera(rid: int, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    import json
    fila = conn.execute("SELECT * FROM report_log WHERE id=?", (rid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    if fila["status"] != "borrador":
        raise HTTPException(400, "Solo se regenera un borrador")
    if user["role"] not in ("admin", "gerente") and user["username"] != fila["username"]:
        raise HTTPException(403, "No tienes permiso")
    d = _dir_informe(rid)
    paquete = json.loads((d / "paquete.json").read_text(encoding="utf-8"))
    version, sistema = prompt_actual()
    r = redacta(conn, paquete, user["username"], sistema, version)
    (d / "texto.md").write_text(r["texto"], encoding="utf-8")
    registra(conn, user["username"], "informe_regenerado", str(rid), "", "")
    conn.commit()
    return {"ok": True, "texto": r["texto"]}


@router.post("/api/informes/{rid}/aprobar")
def aprueba(rid: int, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    fila = conn.execute("SELECT * FROM report_log WHERE id=?", (rid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    if user["role"] not in ("admin", "gerente"):
        raise HTTPException(403, "No tienes permiso")
    creador = conn.execute("SELECT role FROM users WHERE username=?", (fila["username"],)).fetchone()
    if fila["username"] == user["username"] and creador and creador["role"] == "analista":
        raise HTTPException(403, "Quien lo creó siendo analista no puede aprobarlo")
    conn.execute("UPDATE report_log SET status='aprobado', approved_by=? WHERE id=?", (user["username"], rid))
    conn.commit()
    registra(conn, user["username"], "informe_aprobado", str(rid), "", "")
    return {"ok": True}


@router.get("/api/informes/{rid}/exportar")
def exporta(rid: int, formato: str = "md", user: dict = Depends(require_login), conn=Depends(get_db)):
    import json
    from app.exporta import a_excel, a_pdf, a_word, modelo_desde_informe
    fila = conn.execute("SELECT * FROM report_log WHERE id=?", (rid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    if fila["status"] != "aprobado":
        raise HTTPException(403, "Solo un informe aprobado se puede exportar")
    if formato not in ("md", "xlsx", "docx", "pdf"):
        raise HTTPException(400, "Formato inválido")
    d = Path(fila["path"])
    paquete = json.loads((d / "paquete.json").read_text(encoding="utf-8"))
    texto = (d / "texto.md").read_text(encoding="utf-8") if (d / "texto.md").exists() else ""
    imgs = [str(p) for p in sorted(d.glob("*.png"))]
    n_ver = len([p for p in d.glob("texto.md")]) + 1
    modelo = modelo_desde_informe(paquete, texto, fila["title"], fila["username"], fila["approved_by"], fila["hechos_sha"] or "", n_ver, imgs)
    if formato == "md":
        md = d / "informe.md"
        return FileResponse(md, media_type="text/markdown; charset=utf-8", filename=f"informe_{rid}.md")
    if formato == "xlsx":
        from app.contracts import load_contracts
        dest = d / f"informe_{rid}.xlsx"
        a_excel(modelo, dest, load_contracts())
        return FileResponse(dest, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=f"informe_{rid}.xlsx")
    if formato == "docx":
        dest = d / f"informe_{rid}.docx"
        a_word(modelo, dest)
        return FileResponse(dest, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", filename=f"informe_{rid}.docx")
    dest = d / f"informe_{rid}.pdf"
    a_pdf(modelo, dest)
    return FileResponse(dest, media_type="application/pdf", filename=f"informe_{rid}.pdf")


@router.post("/api/informes/{rid}/enviar/vista-previa")
def previa_envio(rid: int, datos: Destinos, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    from app import correo as _co
    fila = conn.execute("SELECT * FROM report_log WHERE id=?", (rid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    if fila["status"] != "aprobado":
        raise HTTPException(403, "Solo un informe aprobado se puede enviar")
    limpios, err = _co.validar_destinatarios(datos.destinatarios)
    previo = _co.vista_previa_envio(rid)
    return {"destinatarios": limpios, "error_destinatarios": err, **previo}


@router.post("/api/informes/{rid}/enviar/confirmar")
def confirma_envio(rid: int, datos: Destinos, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    from app import correo as _co
    fila = conn.execute("SELECT * FROM report_log WHERE id=?", (rid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    if fila["status"] != "aprobado":
        raise HTTPException(403, "Solo un informe aprobado se puede enviar")
    try:
        res = _co.enviar(rid, datos.destinatarios, user["username"], fila["title"], fila["hechos_sha"] or "")
    except ValueError as e:
        raise HTTPException(400, str(e))
    conn.execute("UPDATE report_log SET status='enviado', recipients=? WHERE id=?", (", ".join(res["enviados"]), rid))
    conn.commit()
    registra(conn, user["username"], "informe_enviado", str(rid),
             f"a={', '.join(res['enviados'])} sha={fila['hechos_sha'] or ''}", "")
    return {"ok": True, **res}


@router.get("/api/export/tabla/{tabla}")
def exporta_tabla(tabla: str, motivo: str = "", user: dict = Depends(require_login), conn=Depends(get_db)):
    """Descarga una tabla con las columnas y tipos del contrato (roundtrip ETL)."""
    from app.auth_routes import branch_scope as _bs
    from app.contracts import load_contracts
    from app.exporta import tabla_excel
    from app.kpis import _scope as _sc
    from app.salida import filas_seguras
    from openpyxl import Workbook
    contratos = load_contracts()
    if tabla not in contratos:
        raise HTTPException(404, "Tabla desconocida")
    try:
        scope = _sc(conn, None, _bs(user))
    except PermissionError:
        raise HTTPException(403, "No tienes permiso")
    cols = [c["name"] for c in contratos[tabla]["columns"]]
    tipos = {c["name"]: c["type"] for c in contratos[tabla]["columns"]}
    cols_sql = ", ".join(f'"{c}"' for c in cols)
    if "id_sucursal" in cols and scope:
        ph = ",".join("?" for _ in scope)
        filas = conn.execute(f'SELECT {cols_sql} FROM "{tabla}" WHERE id_sucursal IN ({ph}) LIMIT 5000', scope).fetchall()
    else:
        filas = conn.execute(f'SELECT {cols_sql} FROM "{tabla}" LIMIT 5000').fetchall()
    filas = filas_seguras(conn, user, tabla, [dict(r) for r in filas], motivo or None)
    libro = Workbook()
    hoja = libro.active
    hoja.title = tabla[:31]
    tabla_excel(hoja, None, cols, [[r[c] for c in cols] for r in filas], tipos)
    import io as _io
    buf = _io.BytesIO()
    libro.save(buf)
    buf.seek(0)
    from fastapi.responses import StreamingResponse
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f"attachment; filename={tabla}.xlsx"})
