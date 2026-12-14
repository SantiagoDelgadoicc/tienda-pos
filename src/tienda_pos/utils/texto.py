"""Comparar textos como los escribe un cajero: sin fijarse en mayúsculas ni tildes."""

from __future__ import annotations

import unicodedata


def sin_tildes(texto: str | None) -> str:
    """"Jamón Ñandú" -> "jamon nandu".

    Existe porque `LIKE ... COLLATE NOCASE` de SQLite solo iguala mayúsculas en letras sin
    tilde: "jamon" no encontraba "Jamón", ni "ñandú" a "ÑANDÚ". La ñ se iguala a la n, como la
    escribe quien busca apurado.
    """
    if not texto:
        return ""
    descompuesto = unicodedata.normalize("NFKD", str(texto).casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def patron_like(texto: str) -> str:
    """El patrón de LIKE para buscar `texto` en cualquier parte, ya sin tildes y con `%`, `_` y
    `\\` escapados: buscar "50%" busca eso, no "50" seguido de cualquier cosa. Va con
    `ESCAPE '\\'`."""
    limpio = sin_tildes(" ".join(texto.split()))
    limpio = limpio.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{limpio}%"
