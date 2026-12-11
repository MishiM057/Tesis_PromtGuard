"""Normalización de texto y revisión de las palabras que rodean a un hallazgo."""
from __future__ import annotations

import re
import unicodedata

_TOKEN = re.compile(r"\w+")
_VENTANA_CARACTERES = 300


def normalizar(texto: str) -> str:
    """Pasa el texto a minúsculas y le quita las tildes, para comparar palabras clave."""
    descompuesto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def palabras_alrededor(texto: str, inicio: int, fin: int, n: int = 6) -> tuple[list[str], list[str]]:
    """Devuelve hasta n palabras antes y hasta n palabras después del rango indicado."""
    antes = _TOKEN.findall(normalizar(texto[max(0, inicio - _VENTANA_CARACTERES):inicio]))[-n:]
    despues = _TOKEN.findall(normalizar(texto[fin:fin + _VENTANA_CARACTERES]))[:n]
    return antes, despues


def hay_palabra(texto: str, inicio: int, fin: int, palabras: list[str], n: int = 6) -> bool:
    """Indica si alguna de las palabras aparece cerca del rango, sin distinguir tildes ni mayúsculas."""
    antes, despues = palabras_alrededor(texto, inicio, fin, n)
    vocabulario = {normalizar(p) for p in palabras}
    return any(token in vocabulario for token in antes + despues)
