"""Estructura común de los hallazgos (sección 4 del documento)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

CERTEZAS = ("ALTA", "MEDIA", "BAJA")

# Valores iniciales de confianza por nivel de certeza. Se calibrarán con el conjunto de desarrollo.
CONFIANZA = {"ALTA": 0.95, "MEDIA": 0.75, "BAJA": 0.60}


@dataclass
class Hallazgo:
    """Un dato detectado en el texto, con su posición y la evidencia que lo respalda."""

    categoria: str
    fragmento: str
    inicio: int
    fin: int
    metodos: list[str] = field(default_factory=lambda: ["reglas"])
    confianza: float = 0.0
    certeza: str = "BAJA"
    validado: bool = False
    senales: list[str] = field(default_factory=list)
    ubicacion: dict[str, Any] = field(default_factory=lambda: {"tipo": "prompt"})
    # Campos que se completan en la integración (sección 9 del documento).
    enmascarar: bool = True      # False para hallazgos informativos (I5) o desmarcados por el usuario (I7)
    revisar: bool = False        # True si la confianza está entre 0,50 y 0,79 (I6) o si hubo ambigüedad
    nivel: str = ""              # BAJO, MEDIO o ALTO, según la matriz de riesgo

    def __post_init__(self) -> None:
        if self.certeza not in CERTEZAS:
            raise ValueError(f"Certeza inválida: {self.certeza!r}")
        if not 0 <= self.inicio < self.fin:
            raise ValueError(f"Rango inválido: {self.inicio}-{self.fin}")
        if not 0.0 <= self.confianza <= 1.0:
            raise ValueError(f"Confianza fuera de rango: {self.confianza}")

    def a_diccionario(self) -> dict[str, Any]:
        return asdict(self)
