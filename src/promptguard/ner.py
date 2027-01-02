"""Detección de nombres con un modelo NER (secciones 6.3 y 8.1 del documento).

El modelo se ejecuta con Hugging Face Transformers y se carga desde una carpeta local,
sin conexión a internet. Para las pruebas se puede usar cualquier objeto que tenga el
método ``detectar(texto)`` y devuelva una lista de ``EntidadNER`` (ver ``DetectorNER``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from .contexto import normalizar, palabras_alrededor
from .modelos import Hallazgo

UMBRAL_NOMBRE = 0.80          # puntaje mínimo inicial para aceptar un nombre (Tabla 12)
UMBRAL_DESCARTE = 0.50        # por debajo de este valor el hallazgo se descarta (I6)
MAX_TOKENS_VENTANA = 400      # tamaño de cada ventana; RoBERTa admite hasta 512 tokens
SOLAPE_TOKENS = 50            # tokens compartidos entre ventanas consecutivas
TAMANO_LOTE = 32              # textos cortos que el modelo procesa juntos en una sola pasada

TRATAMIENTOS = {"sr", "sra", "srta", "ing", "dr", "dra", "lic", "abg", "msc", "phd", "don", "dona", "senor", "senora"}
_FRASES_NOMBRE = ("me llamo", "mi nombre es", "soy", "se llama", "su nombre es")
_ENCABEZADOS_NOMBRE = {"nombre", "nombres", "apellido", "apellidos", "cliente", "titular", "paciente", "empleado"}
_ETIQUETAS = {"PER": "NOMBRE", "PERS": "NOMBRE", "ORG": "ENTIDAD", "LOC": "ENTIDAD", "MISC": "ENTIDAD", "OTH": "ENTIDAD"}
_SUBIR = {"BAJA": "MEDIA", "MEDIA": "ALTA", "ALTA": "ALTA"}


@dataclass
class EntidadNER:
    """Entidad tal como la entrega el modelo: etiqueta (PER, ORG, LOC, MISC), posición y puntaje."""

    etiqueta: str
    inicio: int
    fin: int
    puntaje: float


class DetectorNER(Protocol):
    def detectar(self, texto: str) -> list[EntidadNER]: ...


class DetectorTransformers:
    """Ejecuta un modelo de token-classification por ventanas de hasta 400 tokens con solapamiento."""

    def __init__(self, ruta_modelo: str, max_tokens: int = MAX_TOKENS_VENTANA, solape: int = SOLAPE_TOKENS):
        # Importación diferida: el resto del sistema funciona aunque transformers no esté instalado.
        from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline

        self.tokenizer = AutoTokenizer.from_pretrained(ruta_modelo, local_files_only=True)
        modelo = AutoModelForTokenClassification.from_pretrained(ruta_modelo, local_files_only=True)
        self._pipeline = pipeline("token-classification", model=modelo, tokenizer=self.tokenizer,
                                  aggregation_strategy="simple")
        self.max_tokens = max_tokens
        self.solape = solape

    def _ventanas(self, texto: str) -> list[tuple[int, int]]:
        """Divide el texto en rangos de caracteres que caben en la ventana del modelo."""
        # Cada token ocupa al menos un byte: un texto corto cabe entero y no hace falta tokenizarlo dos veces.
        if len(texto.encode("utf-8")) <= self.max_tokens:
            return [(0, len(texto))]
        offsets = self.tokenizer(texto, add_special_tokens=False, return_offsets_mapping=True,
                                 verbose=False)["offset_mapping"]
        if len(offsets) <= self.max_tokens:
            return [(0, len(texto))]
        rangos, paso = [], self.max_tokens - self.solape
        for i in range(0, len(offsets), paso):
            bloque = offsets[i:i + self.max_tokens]
            rangos.append((bloque[0][0], bloque[-1][1]))
            if i + self.max_tokens >= len(offsets):
                break
        return rangos

    def detectar(self, texto: str) -> list[EntidadNER]:
        if not any(c.isalpha() for c in texto):
            return []                     # sin letras no puede haber nombres: se evita ejecutar el modelo
        mejores: dict[tuple[str, int, int], float] = {}
        for desde, hasta in self._ventanas(texto):
            for ent in self._pipeline(texto[desde:hasta]):
                clave = (ent["entity_group"], desde + int(ent["start"]), desde + int(ent["end"]))
                mejores[clave] = max(mejores.get(clave, 0.0), float(ent["score"]))  # sin duplicados entre ventanas
        return [EntidadNER(e, i, f, p) for (e, i, f), p in sorted(mejores.items(), key=lambda x: x[0][1])]

    def detectar_lote(self, textos: list[str], tamano: int = TAMANO_LOTE) -> list[list[EntidadNER]]:
        """Analiza muchos textos a la vez (las celdas de un archivo).

        Los textos cortos van al modelo en grupos de 'tamano', ordenados por longitud para que cada grupo
        tenga textos parecidos y se desperdicie poco relleno. Los largos siguen el camino por ventanas.
        """
        resultados: list[list[EntidadNER]] = [[] for _ in textos]
        cortos = []
        for i, texto in enumerate(textos):
            if not any(c.isalpha() for c in texto):
                continue
            if len(texto.encode("utf-8")) <= self.max_tokens:
                cortos.append(i)
            else:
                resultados[i] = self.detectar(texto)
        cortos.sort(key=lambda i: len(textos[i]))
        salidas = self._pipeline([textos[i] for i in cortos], batch_size=tamano) if cortos else []
        if salidas and isinstance(salidas[0], dict):
            salidas = [salidas]                   # con un solo texto, algunas versiones no devuelven lista de listas
        for i, entidades in zip(cortos, salidas):
            resultados[i] = [EntidadNER(e["entity_group"], int(e["start"]), int(e["end"]), float(e["score"]))
                             for e in sorted(entidades, key=lambda e: e["start"])]
        return resultados


class DetectorPrecalculado:
    """Guarda los resultados de un lote y los entrega como si se calcularan uno por uno.

    Cada texto distinto se analiza una sola vez: en una tabla se repiten mucho ("Ciudad: Quito").
    Si el detector no sabe trabajar por lotes (por ejemplo, el de pruebas), se llama texto por texto.
    """

    def __init__(self, detector: DetectorNER, textos: list[str]):
        unicos = list(dict.fromkeys(textos))
        if hasattr(detector, "detectar_lote"):
            calculados = detector.detectar_lote(unicos)
        else:
            calculados = [detector.detectar(t) for t in unicos]
        self._guardados = dict(zip(unicos, calculados))
        self._detector = detector

    def detectar(self, texto: str) -> list[EntidadNER]:
        if texto in self._guardados:
            return self._guardados[texto]
        return self._detector.detectar(texto)


def _etiqueta_base(etiqueta: str) -> str:
    return etiqueta.split("-")[-1].upper()


def _limpiar(texto: str, entidades: list[EntidadNER]) -> list[EntidadNER]:
    """Recorta espacios y signos de los extremos y descarta las personas que son solo un título."""
    limpias = []
    for ent in entidades:
        inicio, fin = ent.inicio, ent.fin
        while inicio < fin and not texto[inicio].isalnum():
            inicio += 1
        while fin > inicio and not texto[fin - 1].isalnum():
            fin -= 1
        if fin <= inicio:
            continue
        if _ETIQUETAS.get(_etiqueta_base(ent.etiqueta)) == "NOMBRE" and normalizar(texto[inicio:fin]) in TRATAMIENTOS:
            continue                          # "Ing", "Sr"... no son nombres; su puntaje no debe contar
        limpias.append(EntidadNER(ent.etiqueta, inicio, fin, ent.puntaje))
    return limpias


def _unir_personas(texto: str, entidades: list[EntidadNER]) -> list[EntidadNER]:
    """Une entidades PER contiguas (separadas solo por espacios), como 'Juan' + 'Pérez'."""
    unidas: list[EntidadNER] = []
    for ent in sorted(_limpiar(texto, entidades), key=lambda e: e.inicio):
        previa = unidas[-1] if unidas else None
        if (previa and _ETIQUETAS.get(_etiqueta_base(ent.etiqueta)) == "NOMBRE"
                and _ETIQUETAS.get(_etiqueta_base(previa.etiqueta)) == "NOMBRE"
                and texto[previa.fin:ent.inicio].strip() == ""):
            unidas[-1] = EntidadNER("PER", previa.inicio, ent.fin, min(previa.puntaje, ent.puntaje))
        else:
            unidas.append(EntidadNER(ent.etiqueta, ent.inicio, ent.fin, ent.puntaje))
    return unidas


def _quitar_tratamiento(texto: str, inicio: int, fin: int) -> tuple[int, int]:
    """Excluye tratamientos como 'Sr.' o 'Ing.' al inicio del nombre."""
    m = re.match(r"\s*(\w+)\.?\s+", texto[inicio:fin])
    if m and normalizar(m.group(1)) in TRATAMIENTOS:
        inicio += m.end()
    return inicio, fin


def _hay_regla_contextual(texto: str, inicio: int, fin: int) -> str | None:
    antes = normalizar(texto[max(0, inicio - 40):inicio]).strip()
    for frase in _FRASES_NOMBRE:
        if antes.endswith(frase):
            return f"frase:{frase.replace(' ', '_')}"
    palabras_antes, _ = palabras_alrededor(texto, inicio, fin, n=3)
    if palabras_antes and palabras_antes[-1] in TRATAMIENTOS:
        return "tratamiento"
    if any(p in _ENCABEZADOS_NOMBRE for p in palabras_antes):
        return "encabezado_nombre"
    return None


def entidades_a_hallazgos(texto: str, entidades: list[EntidadNER], umbral_nombre: float = UMBRAL_NOMBRE,
                          ubicacion: dict | None = None) -> list[Hallazgo]:
    """Convierte la salida del modelo en hallazgos con la estructura común."""
    hallazgos: list[Hallazgo] = []
    for ent in _unir_personas(texto, entidades):
        categoria = _ETIQUETAS.get(_etiqueta_base(ent.etiqueta))
        if categoria is None or ent.puntaje < UMBRAL_DESCARTE:
            continue
        inicio, fin = ent.inicio, ent.fin
        senales = [f"ner:{_etiqueta_base(ent.etiqueta)}"]
        if categoria == "NOMBRE":
            inicio, fin = _quitar_tratamiento(texto, inicio, fin)
            if fin <= inicio:
                continue
            palabras = len(texto[inicio:fin].split())
            certeza = "MEDIA" if palabras >= 2 else "BAJA"
            regla = _hay_regla_contextual(texto, inicio, fin)
            if regla:
                certeza = _SUBIR[certeza]
                senales.append(regla)
            if ent.puntaje < umbral_nombre and not regla:
                senales.append("puntaje_bajo")
        else:
            certeza = "BAJA"
        hallazgos.append(Hallazgo(
            categoria=categoria, fragmento=texto[inicio:fin], inicio=inicio, fin=fin,
            metodos=["ner"], confianza=round(ent.puntaje, 4), certeza=certeza,
            validado=False, senales=senales,
            ubicacion=dict(ubicacion) if ubicacion else {"tipo": "prompt"},
        ))
    return hallazgos


class DetectorListaNombres:
    """Detector de apoyo para pruebas y demostraciones sin modelo: busca nombres de una lista fija."""

    def __init__(self, nombres: list[str], puntaje: float = 0.95):
        self.nombres = sorted(nombres, key=len, reverse=True)
        self.puntaje = puntaje

    def detectar(self, texto: str) -> list[EntidadNER]:
        encontrados: list[EntidadNER] = []
        for nombre in self.nombres:
            for m in re.finditer(r"(?<!\w)" + re.escape(nombre) + r"(?!\w)", texto):
                if not any(m.start() < e.fin and e.inicio < m.end() for e in encontrados):
                    encontrados.append(EntidadNER("PER", m.start(), m.end(), self.puntaje))
        return sorted(encontrados, key=lambda e: e.inicio)
