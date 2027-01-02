"""Detección por reglas: expresiones regulares y validadores (sección 8 del documento)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .contexto import hay_palabra, normalizar, palabras_alrededor
from .modelos import CONFIANZA, Hallazgo
from .validadores import (
    UMBRAL_ENTROPIA,
    entropia_shannon,
    es_cedula_valida,
    es_ruc_valido,
    es_telefono_ecuador,
    luhn_valido,
    prefijo_tarjeta_valido,
    solo_digitos,
)

RUTA_CONFIG = Path(__file__).resolve().parents[2] / "config" / "reglas.json"

_CORREO = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")
_TELEFONO = re.compile(r"(?<![\w+])(?:\+593[ .-]?|0)(?:9(?:[ .-]?\d){8}|[2-7](?:[ .-]?\d){7})(?!\d)")
_RUC = re.compile(r"(?<!\d)\d{13}(?!\d)")
_CEDULA = re.compile(r"(?<![\d-])\d{9}-?\d(?!\d)")
_NUMERO_LARGO = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?!\d)")
_CUENTA = re.compile(r"(?<![\d-])\d{6,20}(?!\d)")
_PASAPORTE = re.compile(r"\b[A-Za-z]{0,2}\d{6,9}\b")
_PREFIJOS_CREDENCIAL = [
    ("api_clave_prefijo", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")),
    ("clave_privada", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("url_con_credenciales", re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s:/@]+:[^\s/@]+@\S+")),
]
_VARIANTES = {"a": "aá", "e": "eé", "i": "ií", "o": "oó", "u": "uúü", "n": "nñ"}


def cargar_config(ruta: Path = RUTA_CONFIG) -> dict:
    with open(ruta, encoding="utf-8") as archivo:
        return json.load(archivo)


def detectar_reglas(texto: str, config: dict | None = None) -> list[Hallazgo]:
    """Devuelve los hallazgos de reglas, ordenados por posición y sin solapes."""
    cfg = config if config is not None else cargar_config()
    candidatos: list[Hallazgo] = []
    candidatos += _detectar_credenciales(texto, cfg)
    candidatos += _detectar_correos(texto)
    candidatos += _detectar_telefonos(texto, cfg)
    candidatos += _detectar_ruc(texto, cfg)
    candidatos += _detectar_cedulas(texto, cfg)
    candidatos += _detectar_tarjetas(texto, cfg)
    candidatos += _detectar_pasaportes(texto, cfg)
    candidatos += _detectar_cuentas(texto, cfg)
    candidatos += _detectar_sensibles(texto, cfg)
    return _resolver_solapes(candidatos)


def _crear(texto: str, categoria: str, inicio: int, fin: int, certeza: str,
           validado: bool, senales: list[str]) -> Hallazgo:
    return Hallazgo(
        categoria=categoria,
        fragmento=texto[inicio:fin],
        inicio=inicio,
        fin=fin,
        confianza=CONFIANZA[certeza],
        certeza=certeza,
        validado=validado,
        senales=list(senales),
    )


def _resolver_solapes(candidatos: list[Hallazgo]) -> list[Hallazgo]:
    """Conserva el candidato de mayor prioridad (el primero en la lista) cuando dos rangos se solapan."""
    aceptados: list[Hallazgo] = []
    for candidato in candidatos:
        if any(candidato.inicio < a.fin and a.inicio < candidato.fin for a in aceptados):
            continue
        aceptados.append(candidato)
    return sorted(aceptados, key=lambda h: h.inicio)


def _detectar_credenciales(texto: str, cfg: dict) -> list[Hallazgo]:
    etiquetas = "|".join(re.escape(e) for e in cfg["credenciales"])
    patron = re.compile(
        rf"(?<!\w)({etiquetas})(?!\w)\s*(?::|=|\bes\b)\s*(?P<valor>[^\s,;]{{4,}})",
        re.IGNORECASE,
    )
    resultados: list[Hallazgo] = []
    for m in patron.finditer(texto):
        valor = m.group("valor")
        inicio, fin = m.start("valor"), m.end("valor")
        while valor.endswith("."):
            valor = valor[:-1]
            fin -= 1
        if len(valor) < 4:
            continue
        senales = [f"clave_valor:{normalizar(m.group(1))}"]
        if len(valor) >= 16 and entropia_shannon(valor) >= UMBRAL_ENTROPIA:
            senales.append("entropia_alta")
        resultados.append(_crear(texto, "CREDENCIAL", inicio, fin, "ALTA", True, senales))
    for nombre, patron_prefijo in _PREFIJOS_CREDENCIAL:
        for m in patron_prefijo.finditer(texto):
            resultados.append(_crear(texto, "CREDENCIAL", m.start(), m.end(), "ALTA", True, [f"prefijo:{nombre}"]))
    return resultados


def _detectar_correos(texto: str) -> list[Hallazgo]:
    return [
        _crear(texto, "CORREO", m.start(), m.end(), "ALTA", True, ["formato_correo"])
        for m in _CORREO.finditer(texto)
    ]


def _detectar_telefonos(texto: str, cfg: dict) -> list[Hallazgo]:
    resultados: list[Hallazgo] = []
    for m in _TELEFONO.finditer(texto):
        inicio, fin = m.start(), m.end()
        fragmento = m.group(0)
        digitos = solo_digitos(fragmento)
        if re.fullmatch(r"09\d{7}-?\d", fragmento):         # escrito como una cédula: puede ser cualquiera de los dos
            resultados.append(_resolver_movil_o_cedula(texto, inicio, fin, digitos, cfg))
            continue
        ctx_telefono = hay_palabra(texto, inicio, fin, cfg["telefono"])
        certeza = "ALTA" if fragmento.startswith("+593") or ctx_telefono else "MEDIA"
        senales = ["formato_telefono"] + (["palabra:telefono"] if ctx_telefono else [])
        resultados.append(_crear(texto, "CONTACTO", inicio, fin, certeza, es_telefono_ecuador(fragmento), senales))
    return resultados


def _resolver_movil_o_cedula(texto: str, inicio: int, fin: int, digitos: str, cfg: dict) -> Hallazgo:
    """Número de diez dígitos que empieza por 09: puede ser móvil o cédula de la provincia del Guayas."""
    cedula_ok = es_cedula_valida(digitos)
    ctx_telefono = hay_palabra(texto, inicio, fin, cfg["telefono"])
    ctx_cedula = hay_palabra(texto, inicio, fin, cfg["cedula"])
    if cedula_ok and ctx_cedula and not ctx_telefono:
        return _crear(texto, "CEDULA", inicio, fin, "ALTA", True, ["modulo10", "palabra:cedula"])
    if cedula_ok and ctx_telefono and not ctx_cedula:
        return _crear(texto, "CONTACTO", inicio, fin, "ALTA", True, ["formato_movil", "palabra:telefono"])
    if cedula_ok:
        return _crear(texto, "CEDULA", inicio, fin, "MEDIA", True, ["modulo10", "ambiguo_cedula_telefono"])
    certeza = "ALTA" if ctx_telefono else "MEDIA"
    senales = ["formato_movil"] + (["palabra:telefono"] if ctx_telefono else [])
    return _crear(texto, "CONTACTO", inicio, fin, certeza, True, senales)


def _detectar_ruc(texto: str, cfg: dict) -> list[Hallazgo]:
    resultados: list[Hallazgo] = []
    for m in _RUC.finditer(texto):
        numero = m.group(0)
        if es_ruc_valido(numero):
            resultados.append(_crear(texto, "RUC", m.start(), m.end(), "ALTA", True, ["modulo10", "sufijo_001"]))
        elif hay_palabra(texto, m.start(), m.end(), cfg["ruc"]):
            resultados.append(_crear(texto, "RUC", m.start(), m.end(), "BAJA", False, ["palabra:ruc", "no_valido"]))
    return resultados


def _detectar_cedulas(texto: str, cfg: dict) -> list[Hallazgo]:
    resultados: list[Hallazgo] = []
    for m in _CEDULA.finditer(texto):
        digitos = solo_digitos(m.group(0))
        ctx_cedula = hay_palabra(texto, m.start(), m.end(), cfg["cedula"], oracion=True)
        ctx_cuenta = hay_palabra(texto, m.start(), m.end(), cfg["cuenta"], oracion=True)
        valida = es_cedula_valida(digitos)
        if ctx_cuenta and not (valida and ctx_cedula):
            continue                              # es una cuenta bancaria, aunque por azar cumpla el módulo 10
        if valida:
            senales = ["modulo10"] + (["palabra:cedula"] if ctx_cedula else [])
            resultados.append(_crear(texto, "CEDULA", m.start(), m.end(), "ALTA", True, senales))
        elif ctx_cedula:
            resultados.append(_crear(texto, "CEDULA", m.start(), m.end(), "BAJA", False,
                                     ["palabra:cedula", "no_valida_modulo10"]))
    return resultados


def _detectar_tarjetas(texto: str, cfg: dict) -> list[Hallazgo]:
    resultados: list[Hallazgo] = []
    for m in _NUMERO_LARGO.finditer(texto):
        digitos = solo_digitos(m.group(0))
        if 13 <= len(digitos) <= 19 and luhn_valido(digitos) and prefijo_tarjeta_valido(digitos):
            senales = ["luhn", "prefijo_red"] + (["palabra:tarjeta"] if hay_palabra(texto, m.start(), m.end(), cfg["tarjeta"]) else [])
            resultados.append(_crear(texto, "DATO_FINANCIERO", m.start(), m.end(), "ALTA", True, senales))
    return resultados


def _detectar_pasaportes(texto: str, cfg: dict) -> list[Hallazgo]:
    resultados: list[Hallazgo] = []
    for m in _PASAPORTE.finditer(texto):
        if hay_palabra(texto, m.start(), m.end(), cfg["pasaporte"], n=5):
            resultados.append(_crear(texto, "PASAPORTE", m.start(), m.end(), "MEDIA", False,
                                     ["palabra:pasaporte", "sin_validador"]))
    return resultados


def _detectar_cuentas(texto: str, cfg: dict) -> list[Hallazgo]:
    resultados: list[Hallazgo] = []
    for m in _CUENTA.finditer(texto):
        if hay_palabra(texto, m.start(), m.end(), cfg["cuenta"], oracion=True):
            resultados.append(_crear(texto, "DATO_FINANCIERO", m.start(), m.end(), "MEDIA", False,
                                     ["palabra:cuenta", "sin_validador"]))
    return resultados


def _patron_palabra(palabra: str) -> str:
    """Convierte una palabra en patrón que acepta sus variantes con y sin tilde."""
    partes = []
    for caracter in normalizar(palabra):
        partes.append("[" + _VARIANTES[caracter] + "]" if caracter in _VARIANTES else re.escape(caracter))
    return r"(?<!\w)" + "".join(partes) + r"(?!\w)"


def _detectar_sensibles(texto: str, cfg: dict) -> list[Hallazgo]:
    """Términos del diccionario, buscados con un solo patrón que prueba primero los más largos
    (así "discapacidad visual" gana a "discapacidad").

    Hay vínculo con una persona si antes del término, en la misma oración, aparece un verbo o posesivo
    como "tiene", "es" o "mi". Se mira solo hacia atrás porque en español el verbo va antes del atributo
    ("Ana es católica"), mientras que en "La diabetes es una enfermedad" el "es" viene después.
    """
    patron, tipos, vinculos = _diccionario_sensible(
        tuple((t, tuple(lista)) for t, lista in cfg["sensible"].items()), tuple(cfg["vinculo_sensible"]))
    resultados: list[Hallazgo] = []
    for m in patron.finditer(texto):
        antes, _ = palabras_alrededor(texto, m.start(), m.end(), oracion=True)
        vinculo = bool(vinculos & set(antes))
        senales = [f"tipo:{tipos[normalizar(m.group(0))]}", "vinculo:si" if vinculo else "vinculo:no"]
        resultados.append(_crear(texto, "INFORMACION_SENSIBLE", m.start(), m.end(),
                                 "MEDIA" if vinculo else "BAJA", vinculo, senales))
    return resultados


@lru_cache(maxsize=4)
def _diccionario_sensible(sensible: tuple, vinculo: tuple) -> tuple[re.Pattern, dict[str, str], set[str]]:
    """Arma el patrón una sola vez por configuración; en un archivo se reutiliza en miles de celdas."""
    tipos = {normalizar(p): t for t, lista in sensible for p in lista}
    patron = re.compile("|".join(_patron_palabra(p) for p in sorted(tipos, key=len, reverse=True)), re.IGNORECASE)
    return patron, tipos, {normalizar(p) for p in vinculo}
