# Copias de seguridad y restauración

Para la persona encargada de cuidar los datos. No se necesita saber programar: se copia cada comando en PowerShell, uno por línea.

## Hacer una copia

```powershell
Copy-Item .env.example .env
python tools/backup.py
```

El programa pide la clave de cifrado en consola (o la toma de `BACKUP_KEY` en `.env`). Guarda en `data/backups/` un archivo `branch_AAAA-MM-DD_HHMM.sqlite.enc` y su `branch_AAAA-MM-DD_HHMM.sqlite.enc.sha256`. En pantalla muestra el archivo, su huella y las filas por tabla.

## Qué guarda

La base completa con la API de copia de SQLite (consistente aunque el programa esté en uso), cifrada con Fernet (AES + HMAC) y clave derivada con scrypt. Si un byte cambia, la restauración se rechaza.

## Rotación automática

```powershell
python tools/backup.py
```

Cada copia nueva poda las viejas: se conservan 7 diarias, 4 semanales y 12 mensuales. Lo borrado sale en pantalla como `podada:`.

## Restaurar una copia

```powershell
python tools/restore.py data/backups/branch_2026-12-04_1200.sqlite.enc
```

El programa verifica la huella, descifra y restaura en un archivo NUEVO (no toca la base actual). Compara los conteos por tabla entre la actual y la restaurada y pide confirmación con esta pregunta:

```powershell
¿Reemplazar la base actual? (si/no):
```

Al responder `si`, guarda la actual como `branch.previa_AAAA-MM-DD_HHMM.sqlite` y la reemplaza. Para no preguntar:

```powershell
python tools/restore.py data/backups/branch_2026-12-04_1200.sqlite.enc --si
```

## Probar que funciona

```powershell
python -m pytest tests/test_backup.py -q
```

Respalda, borra una tabla, restaura y compara conteos; rechaza una copia con un byte cambiado; anonimiza una cédula sin romper llaves.

## Archivos y pruebas

Programa: `tools/backup.py`, `tools/restore.py`. Pruebas: `tests/test_backup.py`. Bitácora: la restauración no se registra sola; anote la fecha y el archivo usado.
