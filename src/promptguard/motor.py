"""Motor de análisis de prompts: une reglas, NER, integración, riesgo y enmascaramiento."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Iterable

from .enmascaramiento import asignar_marcadores, posicion_utf16, proteger_texto, vista_parcial
from .integracion import MODOS, integrar
from .modelos import Hallazgo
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


def validar_modo(modo: str, detector_ner: DetectorNER | None) -> None:
    if modo not in MODOS:
        raise ErrorEntrada(f"Modo desconocido: {modo!r}. Use uno de {MODOS}.")
    if modo in ("ner", "hibrido") and detector_ner is None:
        raise ErrorEntrada("El modo seleccionado necesita el modelo NER, que no está cargado.")


def detectar_hallazgos(texto: str, modo: str, detector_ner: DetectorNER | None, cfg: dict,
                       enmascarar_entidades: bool = False, ubicacion: dict | None = None) -> list[Hallazgo]:
    """Detecta e integra los hallazgos de un texto (un prompt o una celda), sin asignar niveles ni marcadores."""
    de_reglas = detectar_reglas(texto, cfg) if modo in ("reglas", "hibrido") else []
    de_ner = entidades_a_hallazgos(texto, detector_ner.detectar(texto)) if detector_ner and modo != "reglas" else []
    hallazgos = integrar(texto, de_reglas, de_ner, modo, enmascarar_entidades)
    if ubicacion is not None:
        hallazgos = [replace(h, ubicacion=dict(ubicacion)) for h in hallazgos]
    return hallazgos


def hallazgo_a_diccionario(h: Hallazgo, marcador: str | None, texto: str) -> dict[str, Any]:
    """Lo que la API devuelve de cada hallazgo. Nunca incluye el valor completo, solo una vista parcial."""
    return {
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
        "vista": vista_parcial(h.fragmento),
        "senales": h.senales,
        "ubicacion": h.ubicacion,
    }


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
    validar_modo(modo, detector_ner)

    cfg = config if config is not None else cargar_config()
    hallazgos = detectar_hallazgos(texto, modo, detector_ner, cfg, enmascarar_entidades)
    quitar = {tuple(r) for r in desmarcados}
    hallazgos = [replace(h, enmascarar=False, senales=h.senales + ["desmarcado_por_usuario"])
                 if (h.inicio, h.fin) in quitar else h for h in hallazgos]
    hallazgos = asignar_niveles(hallazgos)
    marcadores = asignar_marcadores(hallazgos)

    return Resultado(modo=modo, texto_protegido=proteger_texto(texto, hallazgos, marcadores),
                     nivel_global=nivel_global(hallazgos),
                     hallazgos=[hallazgo_a_diccionario(h, m, texto) for h, m in zip(hallazgos, marcadores)],
                     advertencias=advertencias(hallazgos))
