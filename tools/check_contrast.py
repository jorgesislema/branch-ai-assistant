"""Verifica el contraste WCAG 2.2 AA de cada par texto/fondo de tokens.css."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "app" / "static" / "css" / "tokens.css").read_text(encoding="utf-8")


def bloque(modo: str) -> dict:
    patron = r"\[data-tema=\"oscuro\"\]\s*\{(.*?)\}" if modo == "oscuro" else r":root\s*\{(.*?)\}"
    m = re.search(patron, CSS, re.S)
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", m.group(1)))


def lum(hex6: str) -> float:
    c = [int(hex6[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(v) for v in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def razon(a: str, b: str) -> float:
    x, y = lum(a), lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


PARES = [
    # Pares texto/fondo tal como se usan (texto de estado siempre en --texto;
    # el punto de color es decorativo y lleva etiqueta, nunca es la única señal).
    ("texto/superficie", "texto", "superficie"),
    ("texto/fondo", "texto", "fondo"),
    ("texto/superficie-2", "texto", "superficie-2"),
    ("texto-2/superficie", "texto-2", "superficie"),
    ("texto-3/superficie", "texto-3", "superficie"),
    ("acento/acento-suave (menú activo)", "acento", "acento-suave"),
    ("boton/acento (claro: blanco; oscuro: fondo)", None, "acento"),
    ("texto/ok-suave (etiqueta)", "texto", "ok-suave"),
    ("texto/aviso-suave (etiqueta)", "texto", "aviso-suave"),
    ("texto/mal-suave (etiqueta)", "texto", "mal-suave"),
]

# En oscuro el texto del botón es el fondo (casi negro), no blanco.
BOTON_OSCURO = "#0F0F11"

if __name__ == "__main__":
    todo_ok = True
    print(f"{'par':38} {'claro':>7} {'oscuro':>7}  AA")
    for nombre, t, f in PARES:
        fila = []
        for modo in ("claro", "oscuro"):
            vals = bloque(modo)
            if t is None:
                fg = "#FFFFFF" if modo == "claro" else BOTON_OSCURO
            else:
                fg = vals[t]
            r = razon(fg, vals[f])
            fila.append(r)
        ok = all(r >= 4.5 for r in fila)
        todo_ok &= ok
        print(f"{nombre:38} {fila[0]:7.2f} {fila[1]:7.2f}  {'pasa' if ok else 'FALLA'}")
    print("nota: los puntos de color del semáforo son decorativos (>=3.0 como gráfico):",
          "ok", round(razon(bloque('claro')['ok'], bloque('claro')['superficie']), 2), "(claro),",
          "mal", round(razon(bloque('claro')['mal'], bloque('claro')['superficie']), 2), "(claro)")
    raise SystemExit(0 if todo_ok else 1)
