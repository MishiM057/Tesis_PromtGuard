"""Funciones de apoyo para las pruebas: generar cédulas válidas y libros de Excel en memoria."""
import io

from openpyxl import Workbook, load_workbook


def cedula(nueve_digitos: str) -> str:
    """Completa una cédula con su dígito verificador (Módulo 10). Ejemplo: cedula('010234567') -> '0102345675'."""
    suma = 0
    for i, d in enumerate(nueve_digitos):
        producto = int(d) * (2 if i % 2 == 0 else 1)
        suma += producto - 9 if producto > 9 else producto
    return nueve_digitos + str((10 - suma % 10) % 10)


def crear_xlsx(hojas: dict[str, list[list]]) -> bytes:
    """Crea un libro .xlsx en memoria. hojas = {"Clientes": [[fila1], [fila2], ...]}."""
    libro = Workbook()
    libro.remove(libro.active)
    for nombre, filas in hojas.items():
        hoja = libro.create_sheet(nombre)
        for fila in filas:
            hoja.append(fila)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def leer_xlsx(contenido: bytes) -> dict[str, list[list]]:
    libro = load_workbook(io.BytesIO(contenido))
    return {hoja.title: [list(f) for f in hoja.iter_rows(values_only=True)] for hoja in libro.worksheets}
