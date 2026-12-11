"""Motor de análisis de prompts: une reglas, NER, integración, riesgo y enmascaramiento."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Iterable

from .enmascaramiento import asignar_marcadores, posicion_utf16, proteger_texto, vista_parcial
from .integracion import MODOS, integrar
from .ner import DetectorNER, entidades_a_hallazgos
from .reglas import cargar_config, detectar_reglas
from .riesgo import advertencias, asignar_niveles, nivel_global

LIMITE_CARACTERES = 20_000


class ErrorEntrada(ValueError):
    """Entrada no válida: texto vacío, demasiado largo o modo sin el detector que necesita."""


@dataclass
class Resultado:
    modo: str
    texto_protegido: str
    nivel_global: str
    hallazgos: list[dict[str, Any]] = field(default_factory=list)
    advertencias: list[dict[str, str]] = field(default_factory=list)

    def a_diccionario(self) -> dict[str, Any]:
        return {"modo": self.modo, "texto_protegido": self.texto_protegido, "nivel_global": self.nivel_global,
                "hallazgos": self.hallazgos, "advertencias": self.advertencias}


def analizar(texto: str, modo: str = "hibrido", detector_ner: DetectorNER | None = None,
             config: dict | None = None, enmascarar_entidades: bool = False,
             desmarcados: Iterable[tuple[int, int]] = ()) -> Resultado:
    """Analiza un prompt y devuelve su versión protegida.

    desmarcados: rangos (inicio, fin) que el usuario indicó que no son datos sensibles (regla I7).
    """
    if not isinstance(texto, str) or not texto.strip():
        raise ErrorEntrada("El texto está vacío.")
    if len(texto) > LIMITE_CARACTERES:
        raise ErrorEntrada(f"El texto supera el límite de {LIMITE_CARACTERES:,} caracteres.".replace(",", "."))
    if modo not in MODOS:
        raise ErrorEntrada(f"Modo desconocido: {modo!r}. Use uno de {MODOS}.")
    if modo in ("ner", "hibrido") and detector_ner is None:
        raise ErrorEntrada("El modo seleccionado necesita el modelo NER, que no está cargado.")

    cfg = config if config is not None else cargar_config()
    de_reglas = detectar_reglas(texto, cfg) if modo in ("reglas", "hibrido") else []
    de_ner = entidades_a_hallazgos(texto, detector_ner.detectar(texto)) if detector_ner and modo != "reglas" else []

    hallazgos = integrar(texto, de_reglas, de_ner, modo, enmascarar_entidades)
    quitar = {tuple(r) for r in desmarcados}
    hallazgos = [replace(h, enmascarar=False, senales=h.senales + ["desmarcado_por_usuario"])
                 if (h.inicio, h.fin) in quitar else h for h in hallazgos]
    hallazgos = asignar_niveles(hallazgos)
    marcadores = asignar_marcadores(hallazgos)

    salida = []
    for h, marcador in zip(hallazgos, marcadores):
        salida.append({
            "categoria": h.categoria,
            "metodos": h.metodos,
            "certeza": h.certeza,
            "confianza": h.confianza,
            "nivel": h.nivel,
            "enmascarado": marcador is not None,
            "marcador": marcador,
            "revisar": h.revisar,
            "inicio": h.inicio, "fin": h.fin,
            "inicio_utf16": posicion_utf16(texto, h.inicio), "fin_utf16": posicion_utf16(texto, h.fin),
            "vista": vista_parcial(h.fragmento),       # nunca el valor completo
            "senales": h.senales,
        })
    return Resultado(modo=modo, texto_protegido=proteger_texto(texto, hallazgos, marcadores),
                     nivel_global=nivel_global(hallazgos), hallazgos=salida,
                     advertencias=advertencias(hallazgos))
