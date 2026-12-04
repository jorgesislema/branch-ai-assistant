"""Acceso: login, sesiones, doble factor, roles y sucursales."""
import hashlib
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.audit import registra
from app.config import settings
from app.db import connect
from app.security import (
    carga_recupero,
    codigo_totp,
    guarda_recupero,
    hash_clave,
    hash_recupero,
    nuevos_recupero,
    secreto_totp,
    valida_clave,
    verifica_clave,
    verifica_totp,
)

ROLES = ("admin", "gerente", "analista", "auditor")
MSG_MAL = "Usuario o clave incorrectos"
MSG_BLOQ = "Cuenta bloqueada temporalmente"
MSG_PERMISO = "No tienes permiso"
MSG_EXPIRADA = "Tu sesión expiró"
MSG_MOVIL = "Acceso desde celular no autorizado"
MSG_CSRF = "Falta token CSRF"

MOVIL_RE = re.compile(r"mobile|android|iphone|ipad|tablet|mobi", re.I)
_intentos_ip: dict[str, list[float]] = {}


def _es_movil(ua: str | None) -> bool:
    return bool(ua and MOVIL_RE.search(ua))


def _limite_ip(ip: str) -> bool:
    ahora = time.time()
    lista = [t for t in _intentos_ip.get(ip, []) if ahora - t < 60]
    _intentos_ip[ip] = lista
    return len(lista) >= 30


def _anota_ip(ip: str) -> None:
    _intentos_ip.setdefault(ip, []).append(time.time())


def get_db():
    conn = connect(settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def _cookie_nombre() -> str:
    return "__Host-session" if settings.cookie_secure else "session"


def _ficha(conn, fila) -> dict:
    return {"id": fila["id"], "username": fila["username"], "role": fila["role"],
            "sucursal_id": fila["sucursal_id"], "mobile_allowed": bool(fila["mobile_allowed"]),
            "active": bool(fila["active"]), "totp_enabled": bool(fila["totp_enabled"] if "totp_enabled" in fila.keys() else 0),
            "must_change_password": bool(fila["must_change_password"] if "must_change_password" in fila.keys() else 0)}


def _sesion_valida(conn, token: str | None, ua: str | None, ip: str) -> dict:
    if not token:
        raise HTTPException(401, MSG_PERMISO)
    th = hashlib.sha256(token.encode()).hexdigest()
    ses = conn.execute("SELECT * FROM sessions WHERE token_hash=?", (th,)).fetchone()
    if not ses:
        raise HTTPException(401, MSG_PERMISO)
    try:
        expira = datetime.fromisoformat(ses["expires_at"])
        creada = datetime.fromisoformat(ses["created_at"])
    except (ValueError, TypeError):
        raise HTTPException(401, MSG_EXPIRADA)
    ahora = datetime.now(timezone.utc)
    if creada.tzinfo is None:
        creada = creada.replace(tzinfo=timezone.utc)
    if expira.tzinfo is None:
        expira = expira.replace(tzinfo=timezone.utc)
    if ahora > creada + timedelta(hours=12) or ahora > expira:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (th,))
        conn.commit()
        raise HTTPException(401, MSG_EXPIRADA)
    user = conn.execute("SELECT * FROM users WHERE id=?", (ses["user_id"],)).fetchone()
    if not user or not user["active"]:
        raise HTTPException(401, MSG_PERMISO)
    if settings.mobile_policy_enforce and _es_movil(ua) and not user["mobile_allowed"]:
        registra(conn, user["username"], "acceso_denegado_movil", "", f"ip={ip}", ip)
        raise HTTPException(403, MSG_MOVIL)
    # renueva por actividad sin pasar el tope de 12 horas
    nueva_exp = min(ahora + timedelta(minutes=settings.session_minutes), creada + timedelta(hours=12))
    conn.execute("UPDATE sessions SET expires_at=? WHERE token_hash=?", (nueva_exp.isoformat(), th))
    conn.commit()
    return _ficha(conn, user)


def require_login(request: Request, conn=Depends(get_db)) -> dict:
    return _sesion_valida(conn, request.cookies.get(_cookie_nombre()) or request.cookies.get("session"), request.headers.get("user-agent"), request.client.host if request.client else "")


def require_role(*roles: str):
    def _dep(user: dict = Depends(require_login)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, MSG_PERMISO)
        return user
    return _dep


def branch_scope(user: dict) -> list[int] | None:
    """Sucursales que puede ver. None = todas."""
    if user["sucursal_id"] is None:
        return None
    return [int(user["sucursal_id"])]


def require_csrf(request: Request, user: dict = Depends(require_login), conn=Depends(get_db)) -> dict:
    if request.method in ("POST", "PUT", "DELETE") and request.url.path != "/api/login":
        token = request.cookies.get(_cookie_nombre()) or request.cookies.get("session")
        th = hashlib.sha256((token or "").encode()).hexdigest()
        ses = conn.execute("SELECT csrf FROM sessions WHERE token_hash=?", (th,)).fetchone()
        if not ses or request.headers.get("X-CSRF-Token") != ses["csrf"]:
            raise HTTPException(403, MSG_CSRF)
    return user


class LoginIn(BaseModel):
    username: str
    password: str
    totp: str = ""
    recovery: str = ""


def _bloqueado(fila) -> bool:
    if fila["locked_until"]:
        try:
            hasta = datetime.fromisoformat(fila["locked_until"])
            if hasta.tzinfo is None:
                hasta = hasta.replace(tzinfo=timezone.utc)
            return datetime.now(timezone.utc) < hasta
        except (ValueError, TypeError):
            return False
    return False


router = APIRouter()


@router.post("/api/login")
def login(datos: LoginIn, request: Request, response: Response, conn=Depends(get_db)):
    ip = request.client.host if request.client else ""
    ua = request.headers.get("user-agent")
    if _limite_ip(ip):
        raise HTTPException(429, MSG_BLOQ)
    _anota_ip(ip)
    fila = conn.execute("SELECT * FROM users WHERE username=?", (datos.username.strip(),)).fetchone()
    # mismo tiempo exista o no: verifica contra un hash falso
    falso = "scrypt$n=16384,r=8,p=1$" + "00" * 16 + "$" + "11" * 64
    ok = verifica_clave(datos.password, fila["pw_hash"] if fila else falso)
    if fila and _bloqueado(fila):
        registra(conn, fila["username"], "login_bloqueado", "", f"ip={ip}", ip)
        raise HTTPException(403, MSG_BLOQ)
    if not fila or not fila["active"] or not ok:
        if fila:
            fallos = int(fila["failed_logins"] or 0) + 1
            if fallos >= settings.max_login_failures:
                hasta = (datetime.now(timezone.utc) + timedelta(minutes=settings.lockout_minutes)).isoformat()
                conn.execute("UPDATE users SET failed_logins=?, locked_until=? WHERE id=?", (fallos, hasta, fila["id"]))
                registra(conn, fila["username"], "bloqueo", "", f"ip={ip}", ip)
            else:
                conn.execute("UPDATE users SET failed_logins=? WHERE id=?", (fallos, fila["id"]))
            conn.commit()
            registra(conn, fila["username"], "login_fallo", "", f"ip={ip}", ip)
        time.sleep(0.2)
        raise HTTPException(401, MSG_MAL)
    if settings.mobile_policy_enforce and _es_movil(ua) and not fila["mobile_allowed"]:
        registra(conn, fila["username"], "acceso_denegado_movil", "", f"ip={ip}", ip)
        raise HTTPException(403, MSG_MOVIL)
    # segundo factor obligatorio para admin y auditor
    exige = fila["role"] in ("admin", "auditor") or bool(fila["totp_enabled"])
    if exige and fila["totp_secret"]:
        paso = False
        if datos.totp and fila["totp_secret"] and verifica_totp(fila["totp_secret"], datos.totp):
            paso = True
        elif datos.recovery:
            guardados = carga_recupero(fila["recovery_hashes"])
            h = hash_recupero(datos.recovery)
            if h in guardados:
                guardados.remove(h)
                conn.execute("UPDATE users SET recovery_hashes=? WHERE id=?", (guarda_recupero(guardados), fila["id"]))
                conn.commit()
                paso = True
        if not paso:
            registra(conn, fila["username"], "login_falta_totp", "", f"ip={ip}", ip)
            raise HTTPException(401, MSG_MAL)
    # renueva: borra sesion previa del mismo navegador contra fijacion
    viejo = request.cookies.get(_cookie_nombre()) or request.cookies.get("session")
    if viejo:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(viejo.encode()).hexdigest(),))
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(16)
    ahora = datetime.now(timezone.utc)
    conn.execute("INSERT INTO sessions (token_hash, user_id, csrf, created_at, expires_at, ip, user_agent) VALUES (?,?,?,?,?,?,?)",
                 (hashlib.sha256(token.encode()).hexdigest(), fila["id"], csrf,
                  ahora.isoformat(), (ahora + timedelta(minutes=settings.session_minutes)).isoformat(), ip, ua or ""))
    conn.execute("UPDATE users SET failed_logins=0, locked_until=NULL, last_login=? WHERE id=?", (ahora.isoformat(), fila["id"]))
    conn.commit()
    registra(conn, fila["username"], "login", "", f"ip={ip}", ip)
    response.set_cookie(_cookie_nombre(), token, httponly=True, samesite="strict",
                        secure=settings.cookie_secure, path="/", max_age=settings.session_minutes * 60)
    return {"csrf": csrf, "user": _ficha(conn, conn.execute("SELECT * FROM users WHERE id=?", (fila["id"],)).fetchone()),
            "must_change_password": bool(fila["must_change_password"])}


@router.post("/api/logout")
def logout(request: Request, response: Response, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    token = request.cookies.get(_cookie_nombre()) or request.cookies.get("session")
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
        conn.commit()
    registra(conn, user["username"], "logout", "", "", "")
    response.delete_cookie(_cookie_nombre(), path="/")
    response.delete_cookie("session", path="/")
    return {"ok": True}


@router.get("/api/me")
def me(user: dict = Depends(require_login)):
    return user


@router.get("/api/csrf")
def csrf(request: Request, user: dict = Depends(require_login), conn=Depends(get_db)):
    """Token CSRF de la sesion para los POST/PUT/DELETE del navegador."""
    token = request.cookies.get(_cookie_nombre()) or request.cookies.get("session")
    ses = conn.execute("SELECT csrf FROM sessions WHERE token_hash=?", (hashlib.sha256((token or "").encode()).hexdigest(),)).fetchone()
    return {"csrf": ses["csrf"] if ses else ""}


class CambioClave(BaseModel):
    actual: str
    nueva: str


@router.post("/api/change-password")
def cambia_clave(datos: CambioClave, request: Request, response: Response, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    fila = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    if not verifica_clave(datos.actual, fila["pw_hash"]):
        raise HTTPException(401, MSG_MAL)
    con_totp = bool(fila["totp_enabled"]) or fila["role"] in ("admin", "auditor")
    err = valida_clave(fila["username"], datos.nueva, con_totp)
    if err:
        raise HTTPException(400, err)
    conn.execute("UPDATE users SET pw_hash=?, must_change_password=0 WHERE id=?", (hash_clave(datos.nueva), fila["id"]))
    conn.execute("DELETE FROM sessions WHERE user_id=?", (fila["id"],))
    conn.commit()
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(16)
    ahora = datetime.now(timezone.utc)
    conn.execute("INSERT INTO sessions (token_hash, user_id, csrf, created_at, expires_at) VALUES (?,?,?,?,?)",
                 (hashlib.sha256(token.encode()).hexdigest(), fila["id"], csrf,
                  ahora.isoformat(), (ahora + timedelta(minutes=settings.session_minutes)).isoformat()))
    conn.commit()
    registra(conn, fila["username"], "cambio_clave", "", "", "")
    response.set_cookie(_cookie_nombre(), token, httponly=True, samesite="strict",
                        secure=settings.cookie_secure, path="/", max_age=settings.session_minutes * 60)
    return {"ok": True, "csrf": csrf}


@router.post("/api/totp/setup")
def totp_alta(user: dict = Depends(require_csrf), conn=Depends(get_db)):
    secreto = secreto_totp()
    conn.execute("UPDATE users SET totp_secret=? WHERE id=?", (secreto, user["id"]))
    conn.commit()
    registra(conn, user["username"], "totp_alta", "", "", "")
    return {"secret": secreto, "otpauth": f"otpauth://totp/BranchAI:{user['username']}?secret={secreto}&issuer=BranchAI"}


class TotpActiva(BaseModel):
    codigo: str


@router.post("/api/totp/enable")
def totp_activa(datos: TotpActiva, user: dict = Depends(require_csrf), conn=Depends(get_db)):
    fila = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    if not fila["totp_secret"] or not verifica_totp(fila["totp_secret"], datos.codigo):
        raise HTTPException(400, "Código inválido")
    codigos = nuevos_recupero()
    conn.execute("UPDATE users SET totp_enabled=1, recovery_hashes=? WHERE id=?",
                 (guarda_recupero([hash_recupero(c) for c in codigos]), fila["id"]))
    conn.commit()
    registra(conn, fila["username"], "totp_activo", "", "", "")
    return {"ok": True, "recovery": codigos}


class NuevoUsuario(BaseModel):
    username: str
    password: str
    role: str
    sucursal_id: int | None = None
    mobile_allowed: int = 0


@router.get("/api/users")
def lista_usuarios(admin: dict = Depends(require_role("admin")), conn=Depends(get_db)):
    filas = conn.execute("SELECT id, username, role, sucursal_id, mobile_allowed, active, last_login FROM users ORDER BY username").fetchall()
    return [dict(r) for r in filas]


@router.post("/api/users")
def crea_usuario(datos: NuevoUsuario, admin: dict = Depends(require_csrf), conn=Depends(get_db)):
    if admin["role"] != "admin":
        raise HTTPException(403, MSG_PERMISO)
    if datos.role not in ROLES:
        raise HTTPException(400, "Rol inválido")
    err = valida_clave(datos.username, datos.password, False)
    if err:
        raise HTTPException(400, err)
    try:
        cur = conn.execute("INSERT INTO users (username, pw_hash, role, sucursal_id, mobile_allowed, must_change_password) VALUES (?,?,?,?,?,1)",
                           (datos.username.strip(), hash_clave(datos.password), datos.role, datos.sucursal_id, 1 if datos.mobile_allowed else 0))
        conn.commit()
    except Exception:
        raise HTTPException(400, "Usuario repetido")
    registra(conn, admin["username"], "alta_usuario", datos.username, f"rol={datos.role}", "")
    return {"id": int(cur.lastrowid)}


class CambiaUsuario(BaseModel):
    role: str | None = None
    active: int | None = None
    sucursal_id: int | None = None
    mobile_allowed: int | None = None


@router.put("/api/users/{uid}")
def cambia_usuario(uid: int, datos: CambiaUsuario, admin: dict = Depends(require_csrf), conn=Depends(get_db)):
    if admin["role"] != "admin":
        raise HTTPException(403, MSG_PERMISO)
    fila = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not fila:
        raise HTTPException(404, "No existe")
    if datos.role is not None:
        if datos.role not in ROLES:
            raise HTTPException(400, "Rol inválido")
        if fila["username"] == admin["username"] and datos.role != "admin":
            raise HTTPException(400, "No puedes quitarte el rol admin")
        conn.execute("UPDATE users SET role=? WHERE id=?", (datos.role, uid))
    if datos.active is not None:
        if fila["username"] == admin["username"] and not datos.active:
            raise HTTPException(400, "No puedes desactivarte a ti mismo")
        if datos.active == 0:
            n_admin = conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1 AND id!=?", (uid,)).fetchone()[0]
            if fila["role"] == "admin" and n_admin == 0:
                raise HTTPException(400, "No se puede dejar el sistema sin admin")
        conn.execute("UPDATE users SET active=? WHERE id=?", (1 if datos.active else 0, uid))
    if datos.sucursal_id is not None:
        conn.execute("UPDATE users SET sucursal_id=? WHERE id=?", (datos.sucursal_id, uid))
    if datos.mobile_allowed is not None:
        conn.execute("UPDATE users SET mobile_allowed=? WHERE id=?", (1 if datos.mobile_allowed else 0, uid))
    conn.commit()
    registra(conn, admin["username"], "cambio_usuario", fila["username"], "", "")
    return {"ok": True}


@router.get("/api/audit/verify")
def audit_verify(user: dict = Depends(require_role("admin", "auditor")), conn=Depends(get_db)):
    from app.audit import ancla_ok, verifica
    integra, roto = verifica(conn)
    return {"integra": integra and ancla_ok(conn), "rota_en": roto, "ancla_ok": ancla_ok(conn)}


@router.get("/api/devices/blocked")
def moviles_bloqueados(admin: dict = Depends(require_role("admin")), conn=Depends(get_db)):
    filas = conn.execute("SELECT substr(ts,1,10) AS dia, COUNT(*) AS n FROM audit_log WHERE action='acceso_denegado_movil' GROUP BY dia ORDER BY dia").fetchall()
    return [{"dia": r["dia"], "bloqueados": r["n"]} for r in filas]


def asegura_admin(conn=None) -> str | None:
    """Crea el admin inicial si no hay usuarios. Devuelve la clave generada o None."""
    propia = False
    if conn is None:
        conn = connect(settings.db_path)
        propia = True
    try:
        n = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if n > 0:
            return None
        clave = settings.admin_password or secrets.token_urlsafe(16)
        conn.execute("INSERT INTO users (username, pw_hash, role, mobile_allowed, must_change_password) VALUES (?,?,?,?,1)",
                     (settings.admin_user, hash_clave(clave), "admin", 0))
        conn.commit()
        try:
            registra(conn, settings.admin_user, "alta_admin_inicial", "", "", "")
        except Exception:
            pass
        if not settings.admin_password:
            print(f"Admin inicial: usuario={settings.admin_user} clave={clave} (se muestra una sola vez)")
            return clave
        return None
    finally:
        if propia:
            conn.close()
