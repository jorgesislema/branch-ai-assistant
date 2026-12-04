# Branch AI Assistant

Programa empresarial para una empresa con varias sucursales (Ecuador, USD).
Base local: Python 3.13, FastAPI, SQLite, pandas, openpyxl. Pantalla en HTML y
JavaScript puro. Los datos de `data/raw` y `data/synthetic` son ficticios.

Licencia Apache 2.0 (ver `LICENSE`). Quien copie o distribuya debe incluir el
aviso `NOTICE` y nombrar al autor original, tambien en la pantalla "Acerca de".

## Instalar (Windows, PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

## Arrancar

```powershell
python run.py
```

Abre el navegador en `http://127.0.0.1:PUERTO` y muestra ese mensaje en consola.
Si `APP_PORT=0`, busca un puerto libre. Solo escucha en `127.0.0.1`.

## Probar

```powershell
pytest
```

`GET /health` responde `{"status":"ok","version":"0.1.0"}`.
`GET /about` muestra el texto de `NOTICE`.

## Estructura

- `run.py`: arranque en puerto libre.
- `app/main.py`: servidor FastAPI.
- `app/config.py`: ajustes desde `.env`.
- `app/contracts.py` + `app/contracts.json`: contratos de datos.
- `app/db.py`: esquema SQLite.
- `tools/audit_data.py`: auditoria de solo lectura de `data/raw`.
- `tools/make_test_data.py` + `data/synthetic/`: datos inventados de prueba.
