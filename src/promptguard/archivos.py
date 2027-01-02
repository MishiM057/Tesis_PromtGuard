"""Análisis y protección de archivos CSV y XLSX (secciones 8.2 y 10 del documento).

Flujo: leer el archivo en memoria → analizar cada celda de texto con el mismo motor de los prompts
→ asignar los marcadores en todo el archivo (y el prompt, si viene) → escribir una copia protegida.
El archivo original nunca se modifica y nada se guarda en disco.
"""
from __future__ import annotations

import base64
import csv
import io
import re
import zipfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .contexto import normalizar
from .enmascaramiento import asignar_marcadores, proteger_texto
from .modelos import CONFIANZA, Hallazgo
from .motor import ErrorEntrada, detectar_hallazgos, hallazgo_a_diccionario, validar_modo
from .ner import DetectorNER, DetectorPrecalculado
from .reglas import cargar_config
from .riesgo import advertencias, alerta_volumen, asignar_niveles, nivel_global

# Límites de la sección 6.4 del documento.
LIMITE_BYTES = 5 * 1024 * 1024            # 5 MB
LIMITE_HOJAS = 10
LIMITE_CELDAS = 50_000
LIMITE_DESCOMPRIMIDO = 50 * 1024 * 1024   # 50 MB, contra archivos diseñados para agotar la memoria
FILAS_VISTA_PREVIA = 20

IDENTIFICADORES = {"CEDULA", "RUC", "PASAPORTE"}
PERSONALES = {"NOMBRE", "CEDULA", "PASAPORTE", "CORREO", "CONTACTO"}      # identifican a una persona en su fila
_SUBIR = {"BAJA": "MEDIA", "MEDIA": "ALTA", "ALTA": "ALTA"}


class ErrorArchivo(ErrorEntrada):
    """Archivo vacío, con formato no permitido, dañado o demasiado grande."""

    def __init__(self, mensaje: str, codigo: int = 422):
        super().__init__(mensaje)
        self.codigo = codigo  # código HTTP que devolverá la API (413 = demasiado grande)


@dataclass
class ResultadoArchivo:
    nombre_salida: str
    tipo: str
    contenido: bytes
    nivel_global: str
    alerta_volumen: bool
    resumen: dict[str, Any]
    hallazgos: list[dict[str, Any]] = field(default_factory=list)
    advertencias: list[dict[str, str]] = field(default_factory=list)
    limitaciones: list[str] = field(default_factory=list)
    vista_previa: list[dict[str, Any]] = field(default_factory=list)
    texto_protegido: str | None = None

    def a_diccionario(self, incluir_archivo: bool = True) -> dict[str, Any]:
        datos = {
            "nombre_salida": self.nombre_salida, "tipo": self.tipo, "nivel_global": self.nivel_global,
            "alerta_volumen": self.alerta_volumen, "resumen": self.resumen, "hallazgos": self.hallazgos,
            "advertencias": self.advertencias, "limitaciones": self.limitaciones,
            "vista_previa": self.vista_previa, "texto_protegido": self.texto_protegido,
        }
        if incluir_archivo:
            datos["archivo_base64"] = base64.b64encode(self.contenido).decode("ascii")
        return datos


@dataclass
class _Celda:
    """Una celda con texto que se analiza. 'ref' apunta a la celda original para escribir el resultado."""

    hoja: str
    fila: int
    columna: int
    texto: str
    ref: Any
    hallazgos: list[Hallazgo] = field(default_factory=list)
    protegido: str | None = None


# ----------------------------------------------------------------------------------------------
# Encabezados de columna como contexto (sección 8.2)
# ----------------------------------------------------------------------------------------------

def _palabras(texto: str) -> set[str]:
    return set(re.findall(r"\w+", normalizar(texto)))


def tipo_columna(encabezado: str | None, cfg: dict) -> str | None:
    """Clasifica una columna por su encabezado. Devuelve una categoría o None."""
    if not encabezado:
        return None
    palabras = _palabras(encabezado)
    compacto = re.sub(r"[^a-z0-9]", "", normalizar(encabezado))
    reglas = [
        ("RUC", cfg["ruc"]), ("PASAPORTE", cfg["pasaporte"]), ("CEDULA", cfg["cedula"]),
        ("CONTACTO", cfg["telefono"]), ("DATO_FINANCIERO", cfg["cuenta"] + cfg["tarjeta"]),
        ("CREDENCIAL", cfg["credenciales"]),
    ]
    for categoria, lista in reglas:
        claves = {normalizar(p) for p in lista}
        if palabras & claves or compacto in claves:
            return categoria
    return None


def _es_encabezado(valores: list[str | None]) -> bool:
    """Una primera fila es encabezado si tiene texto y ninguna celda con números ni correos."""
    textos = [v for v in valores if v and v.strip()]
    return bool(textos) and not any(re.search(r"\d|@", v) for v in textos)


def _prefijo(encabezado: str | None) -> str:
    return f"{encabezado.strip()}: " if encabezado else ""


def _analizar_celda(celda: _Celda, encabezado: str | None, tipo_col: str | None, modo: str,
                    detector: DetectorNER | None, cfg: dict, enmascarar_entidades: bool,
                    tipo_archivo: str) -> list[Hallazgo]:
    """Analiza el texto de una celda usando el encabezado como contexto.

    Se antepone "Encabezado: " al valor, para que las reglas y el NER vean la palabra de contexto,
    y luego se descartan los hallazgos del propio encabezado y se corrigen las posiciones.
    """
    prefijo = _prefijo(encabezado)
    n = len(prefijo)
    ubicacion = {"tipo": tipo_archivo, "hoja": celda.hoja, "fila": celda.fila,
                 "columna": get_column_letter(celda.columna),
                 "celda": f"{get_column_letter(celda.columna)}{celda.fila}"}
    hallazgos = []
    for h in detectar_hallazgos(prefijo + celda.texto, modo, detector, cfg, enmascarar_entidades):
        if h.inicio < n:
            continue
        hallazgos.append(replace(h, inicio=h.inicio - n, fin=h.fin - n, ubicacion=dict(ubicacion)))

    # Encabezados de contacto, cuenta o contraseña: suben un nivel la certeza de su categoría.
    if tipo_col in ("CONTACTO", "DATO_FINANCIERO", "CREDENCIAL"):
        hallazgos = [replace(h, certeza=_SUBIR[h.certeza], confianza=max(h.confianza, CONFIANZA[_SUBIR[h.certeza]]),
                             senales=h.senales + [f"encabezado:{tipo_col.lower()}"])
                     if h.categoria == tipo_col else h for h in hallazgos]

    # Encabezados de identificador: cualquier valor no vacío se enmascara, aunque no valide.
    texto = celda.texto
    if tipo_col in IDENTIFICADORES and texto.strip():
        if not any(h.enmascarar and h.categoria == tipo_col for h in hallazgos):
            inicio = len(texto) - len(texto.lstrip())
            fin = len(texto.rstrip())
            hallazgos = [Hallazgo(categoria=tipo_col, fragmento=texto[inicio:fin], inicio=inicio, fin=fin,
                                  metodos=["reglas"], confianza=CONFIANZA["BAJA"], certeza="BAJA",
                                  validado=False, senales=[f"encabezado:{tipo_col.lower()}", "no_valida"],
                                  ubicacion=dict(ubicacion), enmascarar=True, revisar=True)]
    return hallazgos


def _analizar_hoja(nombre: str, filas: list[list[_Celda | None]], modo: str, detector: DetectorNER | None,
                   cfg: dict, enmascarar_entidades: bool, tipo_archivo: str) -> tuple[list[_Celda], bool]:
    """Analiza todas las celdas de una hoja. Devuelve las celdas con texto y si la primera fila es encabezado."""
    celdas: list[_Celda] = []
    encabezados: dict[int, str] = {}
    hay_encabezado = False
    revisada = None
    # El encabezado candidato es la primera fila que tiene algún valor.
    k = next((i for i, fila in enumerate(filas) if any(fila)), None)
    if k is not None:
        primera = [c.texto if c else None for c in filas[k]]
        if _es_encabezado(primera):
            # Se confirma que el encabezado no tenga datos: si alguna celda tiene un hallazgo, es una fila normal.
            candidatas = [c for c in filas[k] if c]
            for c in candidatas:
                c.hallazgos = _analizar_celda(c, None, None, modo, detector, cfg, enmascarar_entidades, tipo_archivo)
            if not any(h.enmascarar for c in candidatas for h in c.hallazgos):
                hay_encabezado = True
                encabezados = {c.columna: c.texto for c in candidatas}
                for c in candidatas:
                    c.hallazgos = []
            else:
                revisada = k
    tipos = {col: tipo_columna(enc, cfg) for col, enc in encabezados.items()}
    if detector is not None and modo != "reglas":
        # Todas las celdas de la hoja pasan por el modelo de una vez, en lotes, antes de recorrerlas.
        detector = DetectorPrecalculado(detector, [
            _prefijo(encabezados.get(c.columna)) + c.texto
            for i, fila in enumerate(filas) if not (i == k and hay_encabezado) for c in fila if c])
    for i, fila in enumerate(filas):
        if i == k and hay_encabezado:
            continue
        for celda in fila:
            if celda is None:
                continue
            if i != revisada:
                celda.hallazgos = _analizar_celda(celda, encabezados.get(celda.columna), tipos.get(celda.columna),
                                                  modo, detector, cfg, enmascarar_entidades, tipo_archivo)
            celdas.append(celda)
    _vincular_por_fila(celdas)
    return celdas, hay_encabezado


def _vincular_por_fila(celdas: list[_Celda]) -> None:
    """Un término sensible sin vínculo pasa a ser dato personal si su fila identifica a una persona
    (por ejemplo, "diabetes" en la fila de un paciente con su cédula). Se oculta y se marca para revisar."""
    con_persona = {c.fila for c in celdas for h in c.hallazgos if h.enmascarar and h.categoria in PERSONALES}
    for c in celdas:
        if c.fila in con_persona:
            c.hallazgos = [replace(h, certeza="MEDIA", confianza=CONFIANZA["MEDIA"], validado=True,
                                   enmascarar=True, revisar=True,
                                   senales=[s for s in h.senales if s != "vinculo:no"] + ["vinculo:fila"])
                           if h.categoria == "INFORMACION_SENSIBLE" and "vinculo:no" in h.senales else h
                           for h in c.hallazgos]


# ----------------------------------------------------------------------------------------------
# Lectura y escritura de CSV
# ----------------------------------------------------------------------------------------------

class _LibroCSV:
    tipo = "csv"

    def __init__(self, contenido: bytes):
        if contenido.startswith(b"\xef\xbb\xbf"):
            self.codificacion = "utf-8-sig"
        else:
            try:
                contenido.decode("utf-8")
                self.codificacion = "utf-8"
            except UnicodeDecodeError:
                self.codificacion = "latin-1"
        texto = contenido.decode(self.codificacion)
        if "\x00" in texto:
            raise ErrorArchivo("El archivo no parece un CSV de texto.")
        if not texto.strip():
            raise ErrorArchivo("El archivo está vacío.")
        self.fin_linea = "\r\n" if "\r\n" in texto else "\n"
        self.termina_en_salto = texto.endswith(("\n", "\r"))
        self.tenia_comillas = '"' in texto
        primera_linea = texto.splitlines()[0]
        self.delimitador = ";" if primera_linea.count(";") > primera_linea.count(",") else ","
        self.filas = list(csv.reader(io.StringIO(texto, newline=""), delimiter=self.delimitador))
        if sum(1 for f in self.filas for v in f if v.strip()) > LIMITE_CELDAS:
            raise ErrorArchivo(f"El archivo supera el límite de {LIMITE_CELDAS:,} celdas.".replace(",", "."), 413)

    def hojas(self) -> list[tuple[str, list[list[_Celda | None]]]]:
        filas = [[_Celda("CSV", r + 1, c + 1, v, (r, c)) if v.strip() else None for c, v in enumerate(fila)]
                 for r, fila in enumerate(self.filas)]
        return [("CSV", filas)]

    def valor(self, hoja: str, fila: int, columna: int) -> str:
        return self.filas[fila][columna]

    def escribir(self, celdas: list[_Celda]) -> bytes:
        for c in celdas:
            if c.protegido is not None:
                r, k = c.ref
                self.filas[r][k] = c.protegido
        salida = io.StringIO(newline="")
        escritor = csv.writer(salida, delimiter=self.delimitador, lineterminator=self.fin_linea,
                              quoting=csv.QUOTE_MINIMAL)
        escritor.writerows(self.filas)
        texto = salida.getvalue()
        if not self.termina_en_salto and texto.endswith(self.fin_linea):
            texto = texto[:-len(self.fin_linea)]
        return texto.encode(self.codificacion)

    def limitaciones(self) -> list[str]:
        if self.tenia_comillas:
            return ["Las comillas del CSV se conservan solo donde son necesarias (por ejemplo, en valores "
                    "que contienen el delimitador)."]
        return []

    def detalles(self) -> dict[str, Any]:
        return {"codificacion": self.codificacion.replace("utf-8-sig", "utf-8 con BOM"),
                "delimitador": self.delimitador}


# ----------------------------------------------------------------------------------------------
# Lectura y escritura de XLSX
# ----------------------------------------------------------------------------------------------

class _LibroXLSX:
    tipo = "xlsx"

    def __init__(self, contenido: bytes):
        if not contenido.startswith(b"PK"):
            raise ErrorArchivo("El archivo no es un libro de Excel .xlsx válido.")
        try:
            with zipfile.ZipFile(io.BytesIO(contenido)) as zf:
                nombres = zf.namelist()
                descomprimido = sum(info.file_size for info in zf.infolist())
        except zipfile.BadZipFile:
            raise ErrorArchivo("El archivo no es un libro de Excel .xlsx válido.") from None
        if "xl/workbook.xml" not in nombres:
            raise ErrorArchivo("El archivo no es un libro de Excel .xlsx válido.")
        if "xl/vbaProject.bin" in nombres:
            raise ErrorArchivo("El libro contiene macros. Solo se aceptan archivos .xlsx sin macros.")
        if descomprimido > LIMITE_DESCOMPRIMIDO:
            raise ErrorArchivo("El contenido descomprimido del libro supera los 50 MB.", 413)
        self._tiene_objetos = any(n.startswith(("xl/media/", "xl/charts/", "xl/drawings/")) for n in nombres)
        try:
            self.libro = load_workbook(io.BytesIO(contenido))  # usa defusedxml si está instalado
        except Exception:
            raise ErrorArchivo("No se pudo leer el libro de Excel; el archivo puede estar dañado.") from None
        if len(self.libro.worksheets) > LIMITE_HOJAS:
            raise ErrorArchivo(f"El libro tiene más de {LIMITE_HOJAS} hojas.", 413)
        total = sum(1 for ws in self.libro.worksheets for fila in ws.iter_rows(values_only=True)
                    for v in fila if v is not None)
        if total == 0:
            raise ErrorArchivo("El archivo está vacío.")
        if total > LIMITE_CELDAS:
            raise ErrorArchivo(f"El libro supera el límite de {LIMITE_CELDAS:,} celdas.".replace(",", "."), 413)
        self.formulas = 0

    def hojas(self) -> list[tuple[str, list[list[_Celda | None]]]]:
        resultado = []
        for ws in self.libro.worksheets:
            filas = []
            for fila in ws.iter_rows():
                actual: list[_Celda | None] = []
                for celda in fila:
                    v = celda.value
                    if v is None:
                        actual.append(None)
                    elif celda.data_type == "f" or (isinstance(v, str) and v.startswith("=")) \
                            or type(v).__name__ in ("ArrayFormula", "DataTableFormula"):
                        self.formulas += 1                      # las fórmulas no se analizan ni se reescriben
                        actual.append(None)
                    elif isinstance(v, str) and v.strip():
                        actual.append(_Celda(ws.title, celda.row, celda.column, v, celda))
                    elif isinstance(v, int) and not isinstance(v, bool):
                        actual.append(_Celda(ws.title, celda.row, celda.column, str(v), celda))
                    else:
                        actual.append(None)                     # decimales, fechas y booleanos no se tocan
                filas.append(actual)
            resultado.append((ws.title, filas))
        return resultado

    def valor(self, hoja: str, fila: int, columna: int) -> str:
        v = self.libro[hoja].cell(row=fila + 1, column=columna + 1).value
        return "" if v is None else str(v)

    def escribir(self, celdas: list[_Celda]) -> bytes:
        for c in celdas:
            if c.protegido is not None:
                c.ref.value = c.protegido
        salida = io.BytesIO()
        self.libro.save(salida)
        return salida.getvalue()

    def limitaciones(self) -> list[str]:
        avisos = []
        if self.formulas:
            avisos.append(f"Se encontraron {self.formulas} fórmulas: no se analizaron ni se reescribieron.")
        if self._tiene_objetos:
            avisos.append("El libro contiene imágenes, gráficos o dibujos, que pueden perderse en la copia protegida.")
        return avisos

    def detalles(self) -> dict[str, Any]:
        return {"hojas": [ws.title for ws in self.libro.worksheets]}


# ----------------------------------------------------------------------------------------------
# Función principal
# ----------------------------------------------------------------------------------------------

def nombre_protegido(nombre: str) -> str:
    ruta = Path(nombre)
    return f"{ruta.stem}_protegido{ruta.suffix.lower()}"


def _abrir(contenido: bytes, nombre: str):
    extension = Path(nombre).suffix.lower()
    if extension == ".csv":
        return _LibroCSV(contenido)
    if extension == ".xlsx":
        return _LibroXLSX(contenido)
    if extension in (".xlsm", ".xls", ".xlsb"):
        raise ErrorArchivo("Solo se aceptan libros .xlsx sin macros. Guarde el archivo como .xlsx e inténtelo de nuevo.")
    raise ErrorArchivo("Formato no permitido. Solo se aceptan archivos .csv y .xlsx.")


def analizar_archivo(contenido: bytes, nombre: str, modo: str = "hibrido", detector_ner: DetectorNER | None = None,
                     config: dict | None = None, prompt: str | None = None,
                     enmascarar_entidades: bool = False) -> ResultadoArchivo:
    """Analiza un archivo CSV o XLSX (y, opcionalmente, el prompt que lo acompaña) y genera su copia protegida."""
    nombre = (nombre or "").replace("\\", "/").split("/")[-1]   # se ignora cualquier ruta enviada por el cliente
    validar_modo(modo, detector_ner)
    if not contenido:
        raise ErrorArchivo("El archivo está vacío.")
    if len(contenido) > LIMITE_BYTES:
        raise ErrorArchivo("El archivo supera el límite de 5 MB.", 413)
    cfg = config if config is not None else cargar_config()
    libro = _abrir(contenido, nombre)

    # 1. Prompt opcional: se numera junto con el archivo (regla M6).
    hallazgos_prompt: list[Hallazgo] = []
    if prompt and prompt.strip():
        hallazgos_prompt = detectar_hallazgos(prompt, modo, detector_ner, cfg, enmascarar_entidades,
                                              ubicacion={"tipo": "prompt"})

    # 2. Detección en cada celda, hoja por hoja y fila por fila.
    celdas: list[_Celda] = []
    hojas = libro.hojas()
    con_encabezado = {}
    for nombre_hoja, filas in hojas:
        celdas_hoja, con_encabezado[nombre_hoja] = _analizar_hoja(
            nombre_hoja, filas, modo, detector_ner, cfg, enmascarar_entidades, libro.tipo)
        celdas += celdas_hoja

    # 3. Niveles y marcadores sobre todos los hallazgos juntos (M5 y M6), en orden de aparición.
    todos = hallazgos_prompt + [h for c in celdas for h in c.hallazgos]
    todos = asignar_niveles(todos)
    marcadores = asignar_marcadores(todos)

    # 4. Reparto de vuelta: cada celda recibe sus hallazgos con nivel y su texto protegido.
    salida_hallazgos = []
    pos = len(hallazgos_prompt)
    texto_protegido = None
    if prompt and prompt.strip():
        texto_protegido = proteger_texto(prompt, todos[:pos], marcadores[:pos])
        salida_hallazgos += [hallazgo_a_diccionario(h, m, prompt) for h, m in zip(todos[:pos], marcadores[:pos])]
    for c in celdas:
        k = len(c.hallazgos)
        c.hallazgos, marcas = todos[pos:pos + k], marcadores[pos:pos + k]
        pos += k
        if any(marcas):
            c.protegido = proteger_texto(c.texto, c.hallazgos, marcas)
        salida_hallazgos += [hallazgo_a_diccionario(h, m, c.texto) for h, m in zip(c.hallazgos, marcas)]

    # 5. Resumen, agravante de volumen y vista previa.
    afectadas = [c for c in celdas if c.protegido is not None]
    filas_ident = {(c.hoja, c.fila) for c in celdas for h in c.hallazgos
                   if h.enmascarar and h.categoria in IDENTIFICADORES}
    protegidas = {(c.hoja, c.fila, c.columna): c.protegido for c in afectadas}
    vista = []
    for nombre_hoja, filas in hojas:
        vista_filas, marcadas = [], []
        for i, fila in enumerate(filas[:FILAS_VISTA_PREVIA]):
            valores = []
            for j in range(len(fila)):
                protegido = protegidas.get((nombre_hoja, i + 1, j + 1))
                if protegido is not None:
                    marcadas.append([i, j])
                valores.append(protegido if protegido is not None else libro.valor(nombre_hoja, i, j))
            vista_filas.append(valores)
        vista.append({"hoja": nombre_hoja, "con_encabezado": con_encabezado[nombre_hoja],
                      "filas": vista_filas, "celdas_afectadas": marcadas})

    contenido_protegido = libro.escribir(celdas)
    resumen = {
        "celdas_analizadas": len(celdas),
        "celdas_con_hallazgos": len(afectadas),
        "filas_afectadas": len({(c.hoja, c.fila) for c in afectadas}),
        "filas_con_identificadores": len(filas_ident),
        **libro.detalles(),
    }
    return ResultadoArchivo(
        nombre_salida=nombre_protegido(nombre), tipo=libro.tipo, contenido=contenido_protegido,
        nivel_global=nivel_global(todos), alerta_volumen=alerta_volumen(len(filas_ident)), resumen=resumen,
        hallazgos=salida_hallazgos, advertencias=advertencias(todos), limitaciones=libro.limitaciones(),
        vista_previa=vista, texto_protegido=texto_protegido,
    )
