"""Marcadores de sustitución y versión protegida del texto (secciones 7 y 10 del documento)."""
from __future__ import annotations

from .modelos import Hallazgo

CATEGORIAS_NUMERICAS = {"CEDULA", "RUC", "CONTACTO", "DATO_FINANCIERO"}


def clave_valor(h: Hallazgo) -> str:
    """M4: normaliza el valor para reconocer repeticiones (solo dígitos en números)."""
    if h.categoria in CATEGORIAS_NUMERICAS:
        digitos = "".join(c for c in h.fragmento if c.isdigit())
        if h.categoria == "CONTACTO" and digitos.startswith("593"):
            digitos = "0" + digitos[3:]               # +593 99… y 099… son el mismo número
        return digitos
    return " ".join(h.fragmento.split()).lower()


def asignar_marcadores(hallazgos: list[Hallazgo]) -> list[str | None]:
    """M1 a M6. Devuelve un marcador por hallazgo (None si no se enmascara).

    Los hallazgos deben llegar en orden de aparición (posición en el prompt y luego filas del archivo).
    La correspondencia valor → marcador vive solo en esta función (M7): no se guarda ni se devuelve.
    """
    distintos: dict[str, list[str]] = {}
    for h in hallazgos:
        if h.enmascarar:
            lista = distintos.setdefault(h.categoria, [])
            clave = clave_valor(h)
            if clave not in lista:
                lista.append(clave)
    marcadores: list[str | None] = []
    for h in hallazgos:
        if not h.enmascarar:
            marcadores.append(None)
            continue
        valores = distintos[h.categoria]
        if len(valores) == 1:
            marcadores.append(f"[{h.categoria}]")
        else:
            marcadores.append(f"[{h.categoria}_{valores.index(clave_valor(h)) + 1}]")
    return marcadores


def proteger_texto(texto: str, hallazgos: list[Hallazgo], marcadores: list[str | None]) -> str:
    """Sustituye de atrás hacia adelante para que las posiciones sigan siendo válidas."""
    pares = sorted(((h, m) for h, m in zip(hallazgos, marcadores) if m), key=lambda p: p[0].inicio, reverse=True)
    salida = texto
    for h, marcador in pares:
        salida = salida[:h.inicio] + marcador + salida[h.fin:]
    return salida


def vista_parcial(fragmento: str) -> str:
    """Muestra solo los extremos del valor, por ejemplo 01••••••75. El valor completo no sale de la API."""
    limpio = fragmento.strip()
    if len(limpio) <= 4:
        return "•" * len(limpio)
    visibles = 2 if len(limpio) >= 8 else 1
    return limpio[:visibles] + "•" * (len(limpio) - 2 * visibles) + limpio[-visibles:]


def posicion_utf16(texto: str, indice: int) -> int:
    """Convierte una posición de Python (puntos de código) a unidades UTF-16, que usa JavaScript."""
    return len(texto[:indice].encode("utf-16-le")) // 2
