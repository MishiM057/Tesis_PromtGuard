"""Genera los 20 archivos de evaluación de la Tabla 17 (10 CSV y 10 XLSX) con su respuesta correcta.

Ejecutar:  python evaluacion/generar_archivos.py
Resultado: evaluacion/datos/archivos/      los 20 archivos
           evaluacion/datos/archivos.jsonl  las celdas con datos sensibles de cada archivo

Reutiliza los generadores de valores ficticios de generar_datos.py, con una semilla propia.
"""
import csv
import hashlib
import io
import json
from pathlib import Path
from random import Random

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

import generar_datos as gd

gd.azar = Random(2027)          # semilla distinta a la de los prompts, para no repetir valores
azar = gd.azar
CARPETA = Path(__file__).parent / "datos" / "archivos"
RESPUESTAS = Path(__file__).parent / "datos" / "archivos.jsonl"
FILAS = [2, 5, 8, 12, 20, 30, 50, 80, 120, 200]           # una cantidad por cada par CSV/XLSX
OBSERVACIONES_NEUTRAS = ["Cliente frecuente", "Llamar en la tarde", "Pago puntual", "Entrega en oficina", ""]


def observacion():
    """Texto libre: a veces neutro y a veces con un dato sensible dentro. Devuelve (texto, entidades)."""
    tipo = azar.random()
    if tipo < 0.15:
        v, t = azar.choice([par for par in gd.SENSIBLES if par[0] != "es"])
        inicio = len(f"Su hijo {v} ")
        return f"Su hijo {v} {t}", [("INFORMACION_SENSIBLE", inicio, inicio + len(t))]
    if tipo < 0.25:
        ruc = gd.cedula() + "001"
        return f"Factura con RUC {ruc}", [("RUC", 16, 16 + len(ruc))]
    return azar.choice(OBSERVACIONES_NEUTRAS), []


# Cada plantilla: lista de columnas (encabezado, función que devuelve el valor, categoría o None).
def plantilla(nombre):
    p = {}

    def persona():
        p["n"], p["a"], completo = gd.persona()
        return completo

    columnas = {
        "clientes": [("Nombre", persona, "NOMBRE"), ("Cédula", gd.cedula, "CEDULA"),
                     ("Celular", lambda: "0" + "9" + gd.digitos(8), "CONTACTO"),
                     ("Correo", lambda: gd.correo(p["n"], p["a"]), "CORREO"),
                     ("Ciudad", lambda: azar.choice(gd.CIUDADES), None),
                     ("Compras", lambda: round(azar.uniform(5, 900), 2), None),
                     ("Observación", observacion, "LIBRE")],
        "proveedores": [("Razón social", lambda: azar.choice(gd.EMPRESAS), None),
                        ("RUC", lambda: gd.cedula() + "001", "RUC"), ("Contacto", persona, "NOMBRE"),
                        ("Teléfono", gd.telefono, "CONTACTO"), ("Monto", lambda: round(azar.uniform(50, 9000), 2), None)],
        "usuarios": [("Nombre", persona, "NOMBRE"),
                     ("Usuario", lambda: gd.sin_tildes(p["n"][0] + p["a"]).lower(), None),
                     ("Correo", lambda: gd.correo(p["n"], p["a"]), "CORREO"),
                     ("Contraseña", lambda: gd.aleatorio(12, gd.LETRAS + "!#$%"), "CREDENCIAL")],
        "pacientes": [("Paciente", persona, "NOMBRE"), ("Cédula", gd.cedula, "CEDULA"),
                      ("Edad", lambda: azar.randint(18, 90), None),
                      ("Diagnóstico", lambda: azar.choice(["diabetes", "hipertensión", "epilepsia", "cáncer"]),
                       "INFORMACION_SENSIBLE"),
                      ("Tarjeta", gd.tarjeta, "DATO_FINANCIERO")],
    }
    return columnas[nombre]


def construir_filas(nombre, cantidad):
    """Devuelve el encabezado, las filas de valores y las entidades de cada celda (fila, columna)."""
    columnas = plantilla(nombre)
    encabezado = [c[0] for c in columnas]
    filas, entidades = [], {}
    for r in range(cantidad):
        fila = []
        for k, (_, generar, categoria) in enumerate(columnas):
            valor = generar()
            if categoria == "LIBRE":
                valor, ents = valor
                if ents:
                    entidades[(r, k)] = ents
            elif categoria and categoria != "NOMBRE" and azar.random() < 0.05:
                valor = ""                                          # celdas vacías
            elif categoria:
                entidades[(r, k)] = [(categoria, 0, len(str(valor)))]
            fila.append(valor)
        filas.append(fila)
    return encabezado, filas, entidades


def escribir_csv(ruta, encabezado, filas, con_encabezado, delimitador, codificacion):
    salida = io.StringIO(newline="")
    escritor = csv.writer(salida, delimiter=delimitador, lineterminator="\r\n")
    decimal = "," if delimitador == ";" else "."                    # en Ecuador, ";" va con coma decimal
    if con_encabezado:
        escritor.writerow(encabezado)
    for fila in filas:
        escritor.writerow([f"{v:.2f}".replace(".", decimal) if isinstance(v, float) else v for v in fila])
    ruta.write_bytes(salida.getvalue().encode(codificacion))


def escribir_xlsx(ruta, encabezado, filas, con_encabezado, hojas):
    """Reparte las filas en varias hojas y agrega una fila de total con fórmula si hay montos."""
    libro = Workbook()
    libro.remove(libro.active)
    ubicaciones = []                                               # (hoja, fila de Excel) de cada fila de datos
    por_hoja = -(-len(filas) // len(hojas))
    numericas = [k for k, v in enumerate(filas[0]) if isinstance(v, float)]
    for n, nombre_hoja in enumerate(hojas):
        hoja = libro.create_sheet(nombre_hoja)
        if con_encabezado:
            hoja.append(encabezado)
        bloque = filas[n * por_hoja:(n + 1) * por_hoja]
        for fila in bloque:
            hoja.append(fila)
            ubicaciones.append((nombre_hoja, hoja.max_row))
        if numericas and bloque:
            letra = get_column_letter(numericas[0] + 1)
            primera = 2 if con_encabezado else 1
            hoja.cell(hoja.max_row + 1, numericas[0] + 1, f"=SUM({letra}{primera}:{letra}{hoja.max_row})")
    libro.save(ruta)
    return ubicaciones


def main():
    CARPETA.mkdir(parents=True, exist_ok=True)
    plantillas = ["clientes", "proveedores", "usuarios", "pacientes"]
    respuestas = []
    for i in range(20):
        tipo = "csv" if i < 10 else "xlsx"
        nombre = plantillas[i % 4]
        cantidad = FILAS[i % 10]
        con_encabezado = i % 5 != 4                               # 4 de cada 20 archivos sin encabezado
        archivo = f"{i + 1:02d}_{nombre}.{tipo}"
        encabezado, filas, entidades = construir_filas(nombre, cantidad)
        datos = {"archivo": archivo, "tipo": tipo, "plantilla": nombre, "filas": cantidad,
                 "encabezado": con_encabezado}
        if tipo == "csv":
            delimitador = ";" if i % 2 == 0 else ","
            codificacion = ["utf-8-sig", "utf-8", "latin-1"][i % 3]
            escribir_csv(CARPETA / archivo, encabezado, filas, con_encabezado, delimitador, codificacion)
            desfase = 2 if con_encabezado else 1
            ubicaciones = [("CSV", r + desfase) for r in range(cantidad)]
            datos.update(delimitador=delimitador, codificacion=codificacion)
        else:
            hojas = ["Enero", "Febrero", "Marzo"][:1 + i % 3] if cantidad >= 3 else ["Hoja1"]
            ubicaciones = escribir_xlsx(CARPETA / archivo, encabezado, filas, con_encabezado, hojas)
            datos.update(hojas=hojas, formulas=any(isinstance(v, float) for v in filas[0]))
        datos["entidades"] = [
            {"hoja": ubicaciones[r][0], "celda": f"{get_column_letter(k + 1)}{ubicaciones[r][1]}",
             "categoria": cat, "inicio": ini, "fin": fin, "texto": str(filas[r][k])[ini:fin]}
            for (r, k), ents in sorted(entidades.items()) for cat, ini, fin in ents]
        respuestas.append(datos)

    contenido = "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in respuestas)
    RESPUESTAS.write_text(contenido, encoding="utf-8", newline="\n")

    print(f"{'Archivo':<20}{'Filas':>6}{'Encabezado':>12}{'Detalle':>24}{'Datos':>7}")
    for d in respuestas:
        detalle = f"{d['delimitador']} {d['codificacion']}" if d["tipo"] == "csv" else f"{len(d['hojas'])} hoja(s)"
        print(f"{d['archivo']:<20}{d['filas']:>6}{'sí' if d['encabezado'] else 'no':>12}{detalle:>24}"
              f"{len(d['entidades']):>7}")
    print(f"Total de celdas con datos sensibles: {sum(len(d['entidades']) for d in respuestas)}")
    print("Huella de las respuestas:", hashlib.sha256(contenido.encode("utf-8")).hexdigest()[:12])


if __name__ == "__main__":
    main()
