"""Validadores algorítmicos para identificadores ecuatorianos, tarjetas, teléfonos y secretos."""
from __future__ import annotations

import math
import re
from collections import Counter

PROVINCIAS_VALIDAS = frozenset(list(range(1, 25)) + [30])  # 30: ecuatorianos residentes en el exterior
UMBRAL_ENTROPIA = 3.5  # bits por carácter; valor inicial a calibrar


def solo_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto)


def _digito_verificador_modulo10(base: str) -> int:
    """Calcula el dígito verificador de una cédula a partir de sus nueve primeros dígitos."""
    total = 0
    for i, caracter in enumerate(base):
        valor = int(caracter) * (2 if i % 2 == 0 else 1)
        if valor > 9:
            valor -= 9
        total += valor
    return (10 - total % 10) % 10


def es_cedula_valida(numero: str) -> bool:
    """Cédula ecuatoriana: diez dígitos, provincia válida, tercer dígito menor que 6 y verificador correcto."""
    if not re.fullmatch(r"\d{10}", numero):
        return False
    if int(numero[:2]) not in PROVINCIAS_VALIDAS:
        return False
    if int(numero[2]) >= 6:
        return False
    return _digito_verificador_modulo10(numero[:9]) == int(numero[9])


def es_ruc_valido(numero: str) -> bool:
    """RUC de persona natural: trece dígitos, los diez primeros forman una cédula válida y termina en 001."""
    return bool(re.fullmatch(r"\d{13}", numero)) and numero.endswith("001") and es_cedula_valida(numero[:10])


def luhn_valido(numero: str) -> bool:
    """Algoritmo de Luhn para números de tarjeta (solo dígitos)."""
    if not re.fullmatch(r"\d{13,19}", numero):
        return False
    suma = 0
    for i, caracter in enumerate(reversed(numero)):
        digito = int(caracter)
        if i % 2 == 1:
            digito *= 2
            if digito > 9:
                digito -= 9
        suma += digito
    return suma % 10 == 0


def prefijo_tarjeta_valido(numero: str) -> bool:
    """Revisa el prefijo de las redes más comunes: Visa, Mastercard (2221-2720 y 51-55), American Express."""
    if numero.startswith("4"):
        return True
    if re.match(r"5[1-5]", numero):
        return True
    if re.match(r"3[47]", numero):
        return True
    return bool(re.match(r"2(?:22[1-9]|2[3-9]\d|[3-6]\d{2}|7[01]\d|720)", numero))


def es_telefono_ecuador(texto: str) -> bool:
    """Móvil 09 + 8 dígitos, o fijo provincial 02 a 07 + 7 dígitos. Admite prefijo +593."""
    digitos = solo_digitos(texto)
    if texto.strip().startswith("+593"):
        digitos = "0" + digitos[3:]
    return bool(re.fullmatch(r"09\d{8}|0[2-7]\d{7}", digitos))


def entropia_shannon(cadena: str) -> float:
    """Entropía de Shannon en bits por carácter."""
    if not cadena:
        return 0.0
    n = len(cadena)
    return -sum((c / n) * math.log2(c / n) for c in Counter(cadena).values())
