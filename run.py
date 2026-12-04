"""Arranque del programa: busca un puerto libre y levanta el servidor.

Uso:  python run.py
Lee APP_HOST y APP_PORT del archivo .env (ver .env.example).
Si APP_PORT es 0 o esta ocupado, elige otro libre y lo muestra al arrancar.
Siempre escucha solo en 127.0.0.1 salvo cambio consciente en .env.
"""
import socket
import webbrowser

import uvicorn

from app.config import settings


def puerto_libre(host: str, preferido: int) -> int:
    """Devuelve el puerto preferido si esta libre, o uno libre si es 0 u ocupado."""
    if preferido != 0:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind((host, preferido))
                return preferido
        except OSError:
            pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def main() -> None:
    host = settings.app_host
    puerto = puerto_libre(host, settings.app_port)
    print(f"Branch AI Assistant listo en http://{host}:{puerto}")
    try:
        webbrowser.open(f"http://{host}:{puerto}")
    except Exception:
        pass
    uvicorn.run("app.main:app", host=host, port=puerto, log_level="info")


if __name__ == "__main__":
    main()
