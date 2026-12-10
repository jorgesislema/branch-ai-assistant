"""Servidor web: salud, portada, acerca de y API con acceso."""
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings  # noqa: F401  (asegura que .env se valida al arrancar)

log = logging.getLogger(__name__)

VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
NOTICE_PATH = ROOT.parent / "NOTICE"

app = FastAPI(title="Branch AI Assistant", version=VERSION)


@app.middleware("http")
async def cabeceras(request: Request, llamada):
    respuesta = await llamada(request)
    # Scripts y estilos solo locales (sin 'unsafe-inline'): ECharts y el JS
    # propio van en /static. ECharts genera sus estilos por JS (CSSOM) y no
    # necesita ni atributos style ni bloques <style>: se probo en la Tarea C3
    # (la prueba visual con graficos pasa y no hay avisos de CSP en consola).
    respuesta.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'"
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["Referrer-Policy"] = "no-referrer"
    respuesta.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    respuesta.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if request.url.path.startswith("/api"):
        respuesta.headers["Cache-Control"] = "no-store"
    # JS/CSS/HTML propios sin cache: los arreglos entran sin Ctrl+F5.
    if request.url.path.startswith("/static/") or respuesta.headers.get("content-type", "").startswith("text/html"):
        respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@app.exception_handler(Exception)
async def error_generico(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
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
    p = STATIC / "favicon.svg"
    if not p.exists():
        raise HTTPException(404, "Sin icono")
    return FileResponse(p, media_type="image/svg+xml")


def _pagina(nombre: str):
    p = STATIC / nombre
    if not p.exists():
        raise HTTPException(404, "Pagina no encontrada")
    return FileResponse(p, media_type="text/html; charset=utf-8")


@app.get("/", response_class=HTMLResponse)
def portada() -> FileResponse:
    """Pagina inicial vacia de la Tarea 01."""
    return _pagina("index.html")


@app.get("/cargar", response_class=HTMLResponse)
def cargar() -> FileResponse:
    """Pantalla Cargar datos de la Tarea 05."""
    return _pagina("cargar.html")


@app.get("/calidad", response_class=HTMLResponse)
def calidad() -> FileResponse:
    """Pantalla Calidad de datos de la Tarea 06."""
    return _pagina("calidad.html")


@app.get("/demo-ui", response_class=HTMLResponse)
def demo_ui() -> FileResponse:
    """Pagina de demostracion del sistema de diseno (Tarea 09)."""
    return _pagina("demo-ui.html")


@app.get("/resumen", response_class=HTMLResponse)
def resumen() -> FileResponse:
    """Tablero resumen ejecutivo (Tarea 10)."""
    return _pagina("resumen.html")


@app.get("/ventas", response_class=HTMLResponse)
def ventas() -> FileResponse:
    """Tablero Ventas y cobranza (Tarea 11)."""
    return _pagina("ventas.html")


@app.get("/gastos", response_class=HTMLResponse)
def gastos() -> FileResponse:
    """Tablero Gastos (Tarea 11)."""
    return _pagina("gastos.html")


@app.get("/mantenimiento", response_class=HTMLResponse)
def mantenimiento() -> FileResponse:
    """Tablero Mantenimiento y equipos (Tarea 12)."""
    return _pagina("mantenimiento.html")


@app.get("/personal", response_class=HTMLResponse)
def personal() -> FileResponse:
    """Tablero Personal (Tarea 12)."""
    return _pagina("personal.html")


@app.get("/reclamos", response_class=HTMLResponse)
def reclamos() -> FileResponse:
    """Tablero Reclamos y satisfaccion (Tarea 13)."""
    return _pagina("reclamos.html")


@app.get("/comparador", response_class=HTMLResponse)
def comparador() -> FileResponse:
    """Comparador de sucursales (Tarea 13)."""
    return _pagina("comparador.html")


@app.get("/auditoria", response_class=HTMLResponse)
def auditoria() -> FileResponse:
    """Panel del auditor (Tarea 14)."""
    return _pagina("auditoria.html")


@app.get("/alertas", response_class=HTMLResponse)
def alertas() -> FileResponse:
    """Pantalla Alertas e informes programados (Tarea 21)."""
    return _pagina("alertas.html")


@app.get("/informes", response_class=HTMLResponse)
def informes() -> FileResponse:
    """Pantalla Informes (Tarea 18)."""
    return _pagina("informes.html")


@app.get("/gobierno-ia", response_class=HTMLResponse)
def gobierno_ia() -> FileResponse:
    """Pantalla Gobierno de IA (Tarea 15)."""
    return _pagina("gobierno-ia.html")


@app.get("/gobierno", response_class=HTMLResponse)
def gobierno_pag() -> FileResponse:
    """Pantalla Gobierno de la Tarea 07."""
    return _pagina("gobierno.html")


@app.get("/login", response_class=HTMLResponse)
def entrar() -> FileResponse:
    """Pantalla de entrada: usuario, clave, doble factor y cambio obligado."""
    return _pagina("login.html")


PAGINAS_PROTEGIDAS = {"/", "/resumen", "/ventas", "/gastos", "/mantenimiento",
                      "/personal", "/reclamos", "/comparador", "/cargar",
                      "/calidad", "/gobierno", "/auditoria", "/alertas",
                      "/informes", "/gobierno-ia"}


@app.middleware("http")
async def entrada(request: Request, llamada):
    """Sin sesion, las pantallas van a /login y vuelven despues de entrar."""
    if request.method == "GET" and request.url.path in PAGINAS_PROTEGIDAS:
        anonimo = True
        try:
            from app.auth_routes import _cookie_nombre, _sesion_valida
            from app.db import connect as _conecta
            token = request.cookies.get(_cookie_nombre()) or request.cookies.get("session")
            if token:
                conn = _conecta(settings.db_path)
                try:
                    _sesion_valida(conn, token, request.headers.get("user-agent"),
                                    request.client.host if request.client else "")
                    anonimo = False
                except Exception:
                    anonimo = True
                finally:
                    conn.close()
        except Exception:
            anonimo = True
        if anonimo:
            destino = request.url.path
            if request.url.query:
                destino += "?" + request.url.query
            from urllib.parse import quote
            from fastapi.responses import RedirectResponse
            return RedirectResponse("/login?next=" + quote(destino, safe="/?=&"), status_code=303)
    return await llamada(request)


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

from app.powerbi_routes import router as powerbi_router  # noqa: E402

app.include_router(powerbi_router)

app.state.routers_api = [auth_router, upload_router, quality_router, governance_router, kpi_router, ops_router, auditor_router, chat_router, alertas_router, informes_router, powerbi_router]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.alertas import arranca_planificador
    from app.db import connect, init_schema
    conn = connect(settings.db_path)
    try:
        init_schema(conn)
        try:
            from app.rag import ingest_docs
            n = ingest_docs(conn)
            print(f"RAG: {n} trozos indexados")
            if not n:
                print("RAG: aviso: no hay manuales en data/raw/documentos")
        except Exception as e:
            print(f"RAG: aviso: no se pudo indexar ({e})")
    finally:
        conn.close()
    asegura_admin()
    arranca_planificador()
    yield


app.router.lifespan_context = lifespan
