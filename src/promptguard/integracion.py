"""Integración de los hallazgos de reglas y de NER (sección 9.1, reglas I1 a I8).

El resultado es determinista: con el mismo texto y los mismos hallazgos se obtiene siempre la misma salida.
"""
from __future__ import annotations

from dataclasses import replace

from .modelos import Hallazgo

MODOS = ("reglas", "ner", "hibrido")
UMBRAL_ENMASCARAR = 0.80
UMBRAL_DESCARTE = 0.50
TOPE_CONFIANZA = 0.99

# Impacto de cada categoría (Tabla 14). Se usa para desempatar en I2.
ORDEN_IMPACTO = {
    "CREDENCIAL": 3, "INFORMACION_SENSIBLE": 3, "DATO_FINANCIERO": 3, "CEDULA": 3, "RUC": 3, "PASAPORTE": 3,
    "CORREO": 2, "CONTACTO": 2,
    "NOMBRE": 1, "ENTIDAD": 1,
}
INFORMATIVAS = {"ENTIDAD"}


def _solapan(a: Hallazgo, b: Hallazgo) -> bool:
    return a.inicio < b.fin and b.inicio < a.fin


def _dentro(interno: Hallazgo, externo: Hallazgo) -> bool:
    return externo.inicio <= interno.inicio and interno.fin <= externo.fin


def _tiene_contexto(h: Hallazgo) -> bool:
    return any(s.startswith(("palabra:", "frase:", "tratamiento", "encabezado")) for s in h.senales)


def _fusionar(a: Hallazgo, b: Hallazgo) -> Hallazgo:
    """I1: mismo fragmento y categoría. Confianza combinada 1 − (1 − c1)(1 − c2), con tope de 0,99."""
    confianza = min(TOPE_CONFIANZA, 1 - (1 - a.confianza) * (1 - b.confianza))
    certezas = ["BAJA", "MEDIA", "ALTA"]
    return replace(a,
                   metodos=sorted(set(a.metodos) | set(b.metodos)),
                   confianza=round(confianza, 4),
                   certeza=max(a.certeza, b.certeza, key=certezas.index),
                   validado=a.validado or b.validado,
                   senales=a.senales + [s for s in b.senales if s not in a.senales])


def _elegir_categoria(a: Hallazgo, b: Hallazgo) -> Hallazgo:
    """I2: mismo fragmento con categorías distintas."""
    if a.validado != b.validado:
        return a if a.validado else b
    if _tiene_contexto(a) != _tiene_contexto(b):
        return a if _tiene_contexto(a) else b
    ganador = max((a, b), key=lambda h: (ORDEN_IMPACTO.get(h.categoria, 0), "reglas" in h.metodos))
    return replace(ganador, revisar=True, senales=ganador.senales + ["ambiguo_categoria"])


def _recortar(ner: Hallazgo, estructurado: Hallazgo, texto: str) -> Hallazgo | None:
    """I4: el hallazgo de NER se recorta para no invadir el hallazgo estructurado."""
    partes = [(ner.inicio, estructurado.inicio), (estructurado.fin, ner.fin)]
    partes = [(i, f) for i, f in partes if f > i]
    if not partes:
        return None
    inicio, fin = max(partes, key=lambda p: p[1] - p[0])
    fragmento = texto[inicio:fin]
    inicio += len(fragmento) - len(fragmento.lstrip(" ,.;:-"))
    fin -= len(fragmento) - len(fragmento.rstrip(" ,.;:-"))
    if fin - inicio < 2:
        return None
    return replace(ner, inicio=inicio, fin=fin, fragmento=texto[inicio:fin], senales=ner.senales + ["recortado"])


def combinar(texto: str, de_reglas: list[Hallazgo], de_ner: list[Hallazgo]) -> list[Hallazgo]:
    """Aplica I1 a I4. Los hallazgos de reglas se consideran estructurados."""
    resultado = list(de_reglas)
    for n in sorted(de_ner, key=lambda h: (h.inicio, h.fin)):
        choques = [r for r in resultado if _solapan(n, r)]
        if not choques:
            resultado.append(n)
            continue
        actual: Hallazgo | None = n
        for r in choques:
            if actual is None:
                break
            idx = resultado.index(r)
            if (r.inicio, r.fin) == (actual.inicio, actual.fin):
                resultado[idx] = _fusionar(r, actual) if r.categoria == actual.categoria else _elegir_categoria(r, actual)
                actual = None
            elif _dentro(actual, r):                                   # I3: nombre dentro de un correo, etc.
                actual = None
            elif r.categoria == actual.categoria:                      # I4: misma categoría, se unen los rangos
                inicio, fin = min(r.inicio, actual.inicio), max(r.fin, actual.fin)
                resultado[idx] = replace(_fusionar(r, actual), inicio=inicio, fin=fin, fragmento=texto[inicio:fin])
                actual = None
            else:                                                      # I4: prevalece el estructurado
                actual = _recortar(actual, r, texto)
        if actual is not None and not any(_solapan(actual, r) for r in resultado):
            resultado.append(actual)
    return sorted(resultado, key=lambda h: (h.inicio, h.fin))


def aplicar_umbrales(hallazgos: list[Hallazgo], enmascarar_entidades: bool = False) -> list[Hallazgo]:
    """I5 e I6: entidades informativas y umbrales de confianza."""
    salida: list[Hallazgo] = []
    for h in hallazgos:
        if h.confianza < UMBRAL_DESCARTE:
            continue                                                   # se descarta sin conservar el contenido
        revisar = h.revisar or h.confianza < UMBRAL_ENMASCARAR
        enmascarar = h.enmascarar
        if h.categoria in INFORMATIVAS and not enmascarar_entidades:
            enmascarar, revisar = False, False
        if h.categoria == "INFORMACION_SENSIBLE" and "vinculo:no" in h.senales:
            enmascarar, revisar = False, False                         # término informativo, sin persona vinculada
        salida.append(replace(h, enmascarar=enmascarar, revisar=revisar))
    return salida


def integrar(texto: str, de_reglas: list[Hallazgo], de_ner: list[Hallazgo], modo: str = "hibrido",
             enmascarar_entidades: bool = False) -> list[Hallazgo]:
    """I8: los modos 'reglas' y 'ner' no fusionan resultados; usan los mismos umbrales que el híbrido."""
    if modo not in MODOS:
        raise ValueError(f"Modo desconocido: {modo!r}. Use uno de {MODOS}.")
    if modo == "reglas":
        base = sorted(de_reglas, key=lambda h: h.inicio)
    elif modo == "ner":
        base = sorted(de_ner, key=lambda h: h.inicio)
    else:
        base = combinar(texto, de_reglas, de_ner)
    return aplicar_umbrales(base, enmascarar_entidades)
