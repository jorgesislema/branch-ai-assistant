"""Configuracion. Todo viene del archivo .env o de variables de entorno.

Ningun secreto va en el codigo. Ver .env.example.
"""
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)

    # Red: por defecto solo esta maquina. Para abrir a la red hay que cambiarlo a proposito.
    app_host: str = "127.0.0.1"
    app_port: int = 0  # 0 = buscar un puerto libre automaticamente

    db_path: Path = ROOT / "data" / "branch.db"
    upload_dir: Path = ROOT / "data" / "uploads"
    report_dir: Path = ROOT / "data" / "reports"
    powerbi_export_dir: Path = ROOT / "data" / "powerbi"
    powerbi_salt: str = ""  # (secreto) sal para el id estable de clientes en Power BI. Vacio = la exportacion pide configurarla.
    powerbi_auto: bool = False  # true = regenera la exportacion Power BI tras cada carga confirmada
    backup_key: str = ""  # (secreto) clave para cifrar las copias de seguridad. Vacio = se pide en consola.
    max_upload_mb: int = 10

    # Sesiones y acceso
    session_minutes: int = 60
    max_login_failures: int = 5
    lockout_minutes: int = 15
    admin_user: str = "admin"
    admin_password: str = ""  # vacio = se genera al primer arranque y se muestra una sola vez
    cookie_secure: bool = False  # poner true si se sirve con HTTPS

    # Politica de celulares: solo usuarios con permiso "mobile" pueden entrar desde un telefono
    mobile_policy_enforce: bool = True

    # IA (solo modelos gratuitos o muy baratos). Cualquier API compatible con OpenAI.
    ai_enabled: bool = False
    ai_base_url: str = ""
    ai_api_key: str = ""
    ai_model: str = ""
    ai_timeout_s: int = 60
    # Los modelos que razonan gastan tokens antes de responder: 800 se queda corto y deja content vacio.
    ai_max_tokens: int = 3000
    # Tope de llamadas a la IA por usuario y hora (las plantillas y la cache no cuentan).
    ai_max_calls_per_hour: int = 120

    # Correo (SMTP). Los informes se envian solo tras aprobacion humana.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_allowed_domains: str = ""  # lista separada por comas. Vacio = ningun envio

    # Retencion (dias)
    audit_retention_days: int = Field(default=730, ge=30)

    @field_validator("ai_base_url")
    @classmethod
    def _https_si_habilitado(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            return v
        low = v.lower()
        # http solo para pruebas/localhost; en red real la clave iria en claro.
        if low.startswith("http://127.0.0.1") or low.startswith("http://localhost"):
            return v
        if not low.startswith("https://"):
            raise ValueError("AI_BASE_URL debe empezar con https:// (la clave viajaria en claro con http://)")
        return v

    @field_validator("upload_dir", "report_dir", "powerbi_export_dir", "db_path")
    @classmethod
    def _dentro_del_proyecto(cls, v: Path) -> Path:
        p = Path(v)
        if p.is_absolute():
            p = p.resolve()
            if ROOT.resolve() not in p.parents and p != ROOT.resolve():
                raise ValueError(f"ruta fuera del proyecto: {v}")
        return v


settings = Settings()
