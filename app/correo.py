"""Envio de informes aprobados por correo con lista blanca de dominios.

Seguridad: STARTTLS siempre, cuerpo fijo (no lo escribe la IA), maximo 25 MB,
dominios permitidos de SMTP_ALLOWED_DOMAINS. Todo queda en report_log y bitacora.
"""
import hashlib
import logging
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)

MAX_MB = 25
CUERPO_FIJO = (
    "Estimado/a:\n\nAdjunto el informe aprobado generado por Branch AI Assistant.\n"
    "Este correo se envía solo tras aprobación humana. No responda a este mensaje.\n"
)


def _smtp_listo() -> str | None:
    if not settings.smtp_host:
        return "Configura el correo primero"
    if not (settings.smtp_user and settings.smtp_password and settings.smtp_from):
        return "Configura el correo primero"
    return None


def _dominios() -> set[str]:
    return {d.strip().lower() for d in (settings.smtp_allowed_domains or "").split(",") if d.strip()}


def _lee(ruta: str) -> bytes:
    with open(ruta, "rb") as fh:
        return fh.read()


def validar_destinatarios(destinos: list[str]) -> tuple[list[str], str | None]:
    """Devuelve (limpios, error). Rechaza dominios fuera de la lista blanca."""
    limpios = [d.strip() for d in destinos if d.strip()]
    if not limpios:
        return [], "Indica al menos un destinatario"
    permitidos = _dominios()
    if not permitidos:
        return [], "Configura el correo primero"
    for d in limpios:
        if "@" not in d:
            return [], f"Correo inválido: {d}"
        if d.rsplit("@", 1)[1].lower() not in permitidos:
            return [], f"Dominio no permitido: {d}"
    return limpios, None


def adjuntos_informe(rid: int, base: Path) -> list[dict]:
    """PDF y Excel del informe con su sha256. Solo existen si se exportaron."""
    d = base / f"REP-{rid:05d}"
    out = []
    for f in (d / f"informe_{rid}.pdf", d / f"informe_{rid}.xlsx"):
        if f.exists():
            data = f.read_bytes()
            out.append({"nombre": f.name, "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(), "ruta": str(f)})
    return out


def vista_previa_envio(rid: int) -> dict:
    from app.config import settings as _s
    base = Path(_s.report_dir)
    adj = adjuntos_informe(rid, base)
    total = sum(a["bytes"] for a in adj)
    motivo = _smtp_listo()
    if not motivo and total > MAX_MB * 1024 * 1024:
        motivo = f"Supera {MAX_MB} MB"
    return {"adjuntos": [{k: a[k] for k in ("nombre", "bytes", "sha256")} for a in adj],
            "total_bytes": total, "puede": motivo is None, "motivo": motivo or ""}


def enviar(rid: int, destinos: list[str], usuario: str, titulo: str, hechos_sha: str) -> dict:
    """Envia el informe por SMTP. Devuelve {enviados, sha256, bytes}."""
    motivo = _smtp_listo()
    if motivo:
        raise ValueError(motivo)
    limpios, err = validar_destinatarios(destinos)
    if err:
        raise ValueError(err)
    from app.config import settings as _s
    adj = adjuntos_informe(rid, Path(_s.report_dir))
    if not adj:
        raise ValueError("Exporta el informe a PDF o Excel antes de enviarlo")
    total = sum(a["bytes"] for a in adj)
    if total > MAX_MB * 1024 * 1024:
        raise ValueError(f"Supera {MAX_MB} MB")
    msg = EmailMessage()
    msg["Subject"] = f"[Branch AI Assistant] {titulo} (aprobado)"
    msg["From"] = _s.smtp_from
    msg["To"] = ", ".join(limpios)
    msg.set_content(CUERPO_FIJO + f"\nInforme: {titulo}\nHuella: {hechos_sha}\n")
    for a in adj:
        with open(a["ruta"], "rb") as fh:
            data = fh.read()
        ext = a["nombre"].rsplit(".", 1)[-1].lower()
        mt = "application/pdf" if ext == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        msg.add_attachment(data, maintype=mt.split("/")[0], subtype=mt.split("/")[1], filename=a["nombre"])
    with smtplib.SMTP(_s.smtp_host, _s.smtp_port, timeout=30) as cli:
        cli.starttls(context=ssl.create_default_context())
        cli.login(_s.smtp_user, _s.smtp_password)
        cli.send_message(msg)
    return {"enviados": limpios, "adjuntos": len(adj), "bytes": total,
            "sha256": hashlib.sha256(b"".join(_lee(a["ruta"]) for a in adj)).hexdigest()}
