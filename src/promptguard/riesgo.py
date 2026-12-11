"""Niveles de riesgo, agravantes y advertencias (secciones 9.2 y 9.3 del documento)."""
from __future__ import annotations

from dataclasses import replace

from .modelos import Hallazgo

NIVELES = ("BAJO", "MEDIO", "ALTO")

# Tabla 14: impacto de cada categoría.
IMPACTO = {
    "CREDENCIAL": "ALTO", "INFORMACION_SENSIBLE": "ALTO", "DATO_FINANCIERO": "ALTO",
    "CEDULA": "ALTO", "RUC": "ALTO", "PASAPORTE": "ALTO",
    "CORREO": "MEDIO", "CONTACTO": "MEDIO",
    "NOMBRE": "BAJO", "ENTIDAD": "BAJO",
}

# Tabla 15: impacto (filas) × certeza (columnas).
MATRIZ = {
    "ALTO": {"ALTA": "ALTO", "MEDIA": "ALTO", "BAJA": "MEDIO"},
    "MEDIO": {"ALTA": "MEDIO", "MEDIA": "MEDIO", "BAJA": "BAJO"},
    "BAJO": {"ALTA": "BAJO", "MEDIA": "BAJO", "BAJA": "BAJO"},
}

# Categorías que, junto con un nombre, activan el agravante de combinación.
ACOMPANANTES = {"CEDULA", "RUC", "PASAPORTE", "CORREO", "CONTACTO", "DATO_FINANCIERO", "INFORMACION_SENSIBLE"}
UMBRAL_VOLUMEN = 10  # filas con identificadores que activan la alerta de exposición masiva

# Tabla 16: advertencias y recomendaciones por grupo de categorías.
GRUPOS = {
    "CEDULA": "Identificadores", "RUC": "Identificadores", "PASAPORTE": "Identificadores",
    "CORREO": "Contacto", "CONTACTO": "Contacto",
    "NOMBRE": "Nombres", "DATO_FINANCIERO": "Financiera",
    "INFORMACION_SENSIBLE": "Sensible", "CREDENCIAL": "Credenciales",
}
ADVERTENCIAS = {
    "Identificadores": ("Art. 10 (minimización y pertinencia)",
                        "El texto incluye un número que identifica a una persona.",
                        "Revisar si la tarea lo necesita o reemplazarlo por un dato genérico."),
    "Contacto": ("Art. 10 (minimización y confidencialidad)",
                 "Aparece un medio de contacto personal.",
                 "Evaluar si debe incluirse o sustituirlo por un canal institucional."),
    "Nombres": ("Art. 10 (finalidad y minimización)",
                "Se menciona a una persona por su nombre.",
                "Usar un rol, como “cliente” o “empleado”."),
    "Financiera": ("Art. 10 y Art. 37 (seguridad)",
                   "Hay datos de pago o de cuenta.",
                   "Usar solo los últimos dígitos o datos de ejemplo."),
    "Sensible": ("Art. 25 y Art. 10",
                 "El texto vincula a una persona con información especial.",
                 "Eliminar el dato o generalizarlo, y evitar compartir datos de salud u otros datos especiales."),
    "Credenciales": ("Art. 37 (seguridad) y OWASP LLM02",
                     "Posible contraseña, token o clave.",
                     "Eliminarla y, si era real, cambiarla; nunca compartirla con herramientas externas."),
}


def _subir(nivel: str) -> str:
    return NIVELES[min(NIVELES.index(nivel) + 1, len(NIVELES) - 1)]


def nivel_base(h: Hallazgo) -> str:
    return MATRIZ[IMPACTO.get(h.categoria, "BAJO")][h.certeza]


def _clave_grupo(h: Hallazgo) -> tuple:
    """Ámbito del agravante: todo el prompt, o la misma fila y hoja en un archivo."""
    u = h.ubicacion or {}
    if u.get("tipo") == "prompt":
        return ("prompt",)
    return (u.get("tipo"), u.get("hoja"), u.get("fila"))


def asignar_niveles(hallazgos: list[Hallazgo]) -> list[Hallazgo]:
    """Aplica la matriz y el agravante de combinación a los hallazgos que se enmascaran."""
    con_nivel = [replace(h, nivel=nivel_base(h)) for h in hallazgos]
    grupos: dict[tuple, list[int]] = {}
    for i, h in enumerate(con_nivel):
        if h.enmascarar:
            grupos.setdefault(_clave_grupo(h), []).append(i)
    for indices in grupos.values():
        categorias = {con_nivel[i].categoria for i in indices}
        if "NOMBRE" in categorias and categorias & ACOMPANANTES:
            for i in indices:
                h = con_nivel[i]
                if h.categoria == "NOMBRE" or h.categoria in ACOMPANANTES:
                    con_nivel[i] = replace(h, nivel=_subir(h.nivel), senales=h.senales + ["agravante_combinacion"])
    return con_nivel


def nivel_global(hallazgos: list[Hallazgo]) -> str:
    """El nivel de la solicitud es el más alto de sus hallazgos enmascarados; sin hallazgos, 'SIN_RIESGO'."""
    niveles = [h.nivel for h in hallazgos if h.enmascarar and h.nivel]
    return max(niveles, key=NIVELES.index) if niveles else "SIN_RIESGO"


def alerta_volumen(filas_con_identificadores: int) -> bool:
    """Agravante de volumen: diez filas o más con identificadores en un archivo."""
    return filas_con_identificadores >= UMBRAL_VOLUMEN


def advertencias(hallazgos: list[Hallazgo]) -> list[dict]:
    """Una advertencia por grupo de categorías presente, en el orden de la Tabla 16."""
    presentes = {GRUPOS[h.categoria] for h in hallazgos if h.enmascarar and h.categoria in GRUPOS}
    return [
        {"grupo": g, "referencia": ADVERTENCIAS[g][0], "advertencia": ADVERTENCIAS[g][1],
         "recomendacion": ADVERTENCIAS[g][2]}
        for g in ADVERTENCIAS if g in presentes
    ]
