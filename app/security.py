"""Acceso: claves con scrypt, TOTP con la libreria estandar y codigos de recupero."""
import base64
import binascii
import hashlib
import hmac
import json
import secrets
import struct
import time
from pathlib import Path

RULES_DIR = Path(__file__).with_name("rules")
COMMON_PATH = RULES_DIR / "common_passwords.txt"

_comunes: set[str] | None = None


def comunes() -> set[str]:
    """Lista local de claves comunes en minusculas."""
    global _comunes
    if _comunes is None:
        texto = COMMON_PATH.read_text(encoding="utf-8") if COMMON_PATH.exists() else ""
        _comunes = {l.strip().lower() for l in texto.splitlines() if l.strip()}
    return _comunes


def hash_clave(clave: str) -> str:
    """scrypt con sal aleatoria. Formato versionado para poder subir parametros."""
    sal = secrets.token_bytes(16)
    dk = hashlib.scrypt(clave.encode("utf-8"), salt=sal, n=16384, r=8, p=1, dklen=64)
    return f"scrypt$n=16384,r=8,p=1${sal.hex()}${dk.hex()}"


def verifica_clave(clave: str, guardado: str) -> bool:
    """Comparacion en tiempo constante. Acepta el formato de hash_clave."""
    try:
        _, params, sal_hex, dk_hex = guardado.split("$")
        partes = dict(p.split("=") for p in params.split(","))
        dk = hashlib.scrypt(clave.encode("utf-8"), salt=bytes.fromhex(sal_hex),
                            n=int(partes["n"]), r=int(partes["r"]), p=int(partes["p"]), dklen=len(bytes.fromhex(dk_hex)))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def valida_clave(usuario: str, clave: str, con_totp: bool) -> str | None:
    """Reglas NIST 800-63B: largo 12 con segundo factor y 15 sin el. Devuelve error o None."""
    minimo = 12 if con_totp else 15
    if len(clave) < minimo:
        return f"la clave debe tener al menos {minimo} caracteres"
    if usuario and usuario.lower() in clave.lower():
        return "la clave no puede contener el usuario"
    if clave.lower() in comunes():
        return "esa clave es muy comun, elige otra"
    return None


def secreto_totp() -> str:
    """Secreto base32 de 20 bytes para TOTP."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def codigo_totp(secreto_b32: str, momento: int | None = None, digitos: int = 6, paso: int = 30) -> str:
    """Codigo TOTP segun RFC 6238 (SHA1). momento en segundos desde epoch."""
    if momento is None:
        momento = int(time.time())
    if digitos not in (6, 8):
        raise ValueError("digitos debe ser 6 u 8")
    try:
        clave = base64.b32decode(secreto_b32.upper())
    except (binascii.Error, ValueError) as e:
        raise ValueError("secreto TOTP invalido") from e
    contador = int(momento // paso)
    msg = struct.pack(">Q", contador)
    mac = hmac.new(clave, msg, hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    num = struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF
    return str(num % (10 ** digitos)).zfill(digitos)


def verifica_totp(secreto_b32: str, codigo: str, momento: int | None = None, ventana: int = 1) -> bool:
    """Acepta el paso actual y los vecinos por reloj desviado."""
    if momento is None:
        momento = int(time.time())
    digitos = len((codigo or "").strip())
    if digitos not in (6, 8):
        return False
    for d in range(-ventana, ventana + 1):
        try:
            esperado = codigo_totp(secreto_b32, momento + d * 30, digitos)
        except ValueError:
            return False
        if hmac.compare_digest(esperado, codigo.strip()):
            return True
    return False


def nuevos_recupero(n: int = 8) -> list[str]:
    """Codigos de un solo uso para mostrar una vez al usuario."""
    alfabeto = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return ["".join(secrets.choice(alfabeto) for _ in range(10)) for _ in range(n)]


def hash_recupero(codigo: str) -> str:
    return hashlib.sha256(codigo.strip().upper().encode("utf-8")).hexdigest()


def carga_recupero(guardado: str | None) -> list[str]:
    if not guardado:
        return []
    try:
        lista = json.loads(guardado)
        return list(lista) if isinstance(lista, list) else []
    except (ValueError, TypeError):
        return []


def guarda_recupero(hashes: list[str]) -> str:
    return json.dumps(hashes)
