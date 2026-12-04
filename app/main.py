"""Servidor web: salud, portada, acerca de y API con acceso."""
import secrets
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings  # noqa: F401  (asegura que .env se valida al arrancar)

VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
NOTICE_PATH = ROOT.parent / "NOTICE"

app = FastAPI(title="Branch AI Assistant", version=VERSION)


@app.middleware("http")
async def cabeceras(request: Request, llamada):
    respuesta = await llamada(request)
    # Scripts solo locales (sin 'unsafe-inline'): ECharts y el JS propio van en
    # /static. Los estilos en linea se permiten solo porque ECharts los genera
    # de forma dinamica; el JS en linea sigue prohibido.
    respuesta.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'"
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["Referrer-Policy"] = "no-referrer"
    respuesta.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    respuesta.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if request.url.path.startswith("/api"):
        respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@app.exception_handler(Exception)
async def error_generico(request: Request, exc: Exception):
    if isinstance(exc, Exception) and type(exc).__name__ in ("HTTPException",):
        raise exc
    ref = secrets.token_hex(4)
    try:
        from app.audit import registra
        from app.db import connect
        conn = connect(settings.db_path)
        try:
            registra(conn, None, "error_interno", request.url.path, f"ref={ref}", "")
        finally:
            conn.close()
    except Exception:
        pass
    return JSONResponse({"detail": "Error interno", "incident": ref}, status_code=500)


if STATIC.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


@app.get("/health")
def health() -> dict:
    """Salud del servicio para pruebas y monitoreo."""
    return {"status": "ok", "version": VERSION}


@app.get("/favicon.ico")
def favicon() -> FileResponse:
    """Icono para evitar 404 en el navegador."""
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")


@app.get("/", response_class=HTMLResponse)
def portada() -> FileResponse:
    """Pagina inicial vacia de la Tarea 01."""
    return FileResponse(STATIC / "index.html", media_type="text/html; charset=utf-8")


@app.get("/cargar", response_class=HTMLResponse)
def cargar() -> FileResponse:
    """Pantalla Cargar datos de la Tarea 05."""
    return FileResponse(STATIC / "cargar.html", media_type="text/html; charset=utf-8")


@app.get("/calidad", response_class=HTMLResponse)
def calidad() -> FileResponse:
    """Pantalla Calidad de datos de la Tarea 06."""
    return FileResponse(STATIC / "calidad.html", media_type="text/html; charset=utf-8")


@app.get("/demo-ui", response_class=HTMLResponse)
def demo_ui() -> FileResponse:
    """Pagina de demostracion del sistema de diseno (Tarea 09)."""
    return FileResponse(STATIC / "demo-ui.html", media_type="text/html; charset=utf-8")


@app.get("/resumen", response_class=HTMLResponse)
def resumen() -> FileResponse:
    """Tablero resumen ejecutivo (Tarea 10)."""
    return FileResponse(STATIC / "resumen.html", media_type="text/html; charset=utf-8")


@app.get("/ventas", response_class=HTMLResponse)
def ventas() -> FileResponse:
    """Tablero Ventas y cobranza (Tarea 11)."""
    return FileResponse(STATIC / "ventas.html", media_type="text/html; charset=utf-8")


@app.get("/gastos", response_class=HTMLResponse)
def gastos() -> FileResponse:
    """Tablero Gastos (Tarea 11)."""
    return FileResponse(STATIC / "gastos.html", media_type="text/html; charset=utf-8")


@app.get("/mantenimiento", response_class=HTMLResponse)
def mantenimiento() -> FileResponse:
    """Tablero Mantenimiento y equipos (Tarea 12)."""
    return FileResponse(STATIC / "mantenimiento.html", media_type="text/html; charset=utf-8")


@app.get("/personal", response_class=HTMLResponse)
def personal() -> FileResponse:
    """Tablero Personal (Tarea 12)."""
    return FileResponse(STATIC / "personal.html", media_type="text/html; charset=utf-8")


@app.get("/reclamos", response_class=HTMLResponse)
def reclamos() -> FileResponse:
    """Tablero Reclamos y satisfaccion (Tarea 13)."""
    return FileResponse(STATIC / "reclamos.html", media_type="text/html; charset=utf-8")


@app.get("/comparador", response_class=HTMLResponse)
def comparador() -> FileResponse:
    """Comparador de sucursales (Tarea 13)."""
    return FileResponse(STATIC / "comparador.html", media_type="text/html; charset=utf-8")


@app.get("/auditoria", response_class=HTMLResponse)
def auditoria() -> FileResponse:
    """Panel del auditor (Tarea 14)."""
    return FileResponse(STATIC / "auditoria.html", media_type="text/html; charset=utf-8")


@app.get("/alertas", response_class=HTMLResponse)
def alertas() -> FileResponse:
    """Pantalla Alertas e informes programados (Tarea 21)."""
    return FileResponse(STATIC / "alertas.html", media_type="text/html; charset=utf-8")


@app.get("/informes", response_class=HTMLResponse)
def informes() -> FileResponse:
    """Pantalla Informes (Tarea 18)."""
    return FileResponse(STATIC / "informes.html", media_type="text/html; charset=utf-8")


@app.get("/gobierno-ia", response_class=HTMLResponse)
def gobierno_ia() -> FileResponse:
    """Pantalla Gobierno de IA (Tarea 15)."""
    return FileResponse(STATIC / "gobierno-ia.html", media_type="text/html; charset=utf-8")


@app.get("/gobierno", response_class=HTMLResponse)
def gobierno_pag() -> FileResponse:
    """Pantalla Gobierno de la Tarea 07."""
    return FileResponse(STATIC / "gobierno.html", media_type="text/html; charset=utf-8")


@app.get("/about", response_class=HTMLResponse)
def acerca_de() -> str:
    """Pagina Acerca de con el texto del archivo NOTICE (autoria y licencia)."""
    texto = NOTICE_PATH.read_text(encoding="utf-8") if NOTICE_PATH.exists() else ""
    seguro = (
        texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
    return (
        "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
        "<title>Acerca de - Branch AI Assistant</title></head><body>"
        "<main><h1>Acerca de</h1>"
        f"<pre>{seguro}</pre>"
        "<p><a href='/'>Volver</a></p>"
        "</main></body></html>"
    )


from app.auth_routes import asegura_admin, router as auth_router  # noqa: E402

app.include_router(auth_router)

from app.upload_routes import router as upload_router  # noqa: E402

app.include_router(upload_router)

from app.quality_routes import router as quality_router  # noqa: E402

app.include_router(quality_router)

from app.governance_routes import router as governance_router  # noqa: E402

app.include_router(governance_router)

from app.kpi_routes import router as kpi_router  # noqa: E402

app.include_router(kpi_router)

from app.ops_routes import router as ops_router  # noqa: E402

app.include_router(ops_router)

from app.auditor_routes import router as auditor_router  # noqa: E402

app.include_router(auditor_router)

from app.chat_routes import router as chat_router  # noqa: E402

app.include_router(chat_router)

from app.alertas_routes import router as alertas_router  # noqa: E402

app.include_router(alertas_router)

from app.informes_routes import router as informes_router  # noqa: E402

app.include_router(informes_router)

app.state.routers_api = [auth_router, upload_router, quality_router, governance_router, kpi_router, ops_router, auditor_router, chat_router, alertas_router, informes_router]


@app.on_event("startup")
def arranque() -> None:
    from app.alertas import arranca_planificador
    from app.db import connect, init_schema
    conn = connect(settings.db_path)
    try:
        init_schema(conn)
    finally:
        conn.close()
    asegura_admin()
    arranca_planificador()
