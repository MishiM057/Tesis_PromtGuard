"""Demostración de archivos: crea un Excel y un CSV de ejemplo y genera sus copias protegidas.

Ejecutar:  python demo_archivos.py
Resultado: carpeta "ejemplos" con clientes.xlsx, clientes_protegido.xlsx, clientes.csv y clientes_protegido.csv
Todos los datos son ficticios.
"""
import sys
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).parent / "src"))

from promptguard.archivos import analizar_archivo  # noqa: E402
from promptguard.ner import DetectorListaNombres  # noqa: E402

carpeta = Path(__file__).parent / "ejemplos"
carpeta.mkdir(exist_ok=True)

# Mientras no se instale el modelo real, una lista fija de nombres simula el componente NER.
detector = DetectorListaNombres(["Juan Pérez", "María López", "Ana Torres"])

# 1. Excel de clientes (escenario E7)
libro = Workbook()
hoja = libro.active
hoja.title = "Clientes"
hoja.append(["Nombre", "Cédula", "Celular", "Correo", "Compras"])
hoja.append(["Juan Pérez", "0102345675", "0991234567", "juan.perez@correo.com", 150.50])
hoja.append(["María López", "1704567898", "0987654321", "maria.lopez@correo.com", 80.00])
hoja.append(["Juan Pérez", "0102345675", "0991234567", "juan.perez@correo.com", 20.75])
hoja.append(["Ana Torres", "1234567890", "022345678", "ana.torres@correo.com", 310.00])
libro.save(carpeta / "clientes.xlsx")

# 2. CSV con punto y coma, tildes y BOM (escenario E8)
csv_texto = ("Nombre;Cédula;Ciudad;Observación\r\n"
             "Juan Pérez;0102345675;Quito;Cliente frecuente\r\n"
             "María López;1704567898;Cuenca;Paga con tarjeta 4111 1111 1111 1111\r\n")
(carpeta / "clientes.csv").write_bytes(b"\xef\xbb\xbf" + csv_texto.encode("utf-8"))

for nombre in ("clientes.xlsx", "clientes.csv"):
    original = carpeta / nombre
    resultado = analizar_archivo(original.read_bytes(), nombre, modo="hibrido", detector_ner=detector)
    (carpeta / resultado.nombre_salida).write_bytes(resultado.contenido)

    print("=" * 70)
    print(f"ARCHIVO: {nombre}  ->  {resultado.nombre_salida}")
    print(f"Nivel global: {resultado.nivel_global}   Alerta de volumen: {resultado.alerta_volumen}")
    print(f"Resumen: {resultado.resumen}")
    print("Vista previa de la copia protegida:")
    for fila in resultado.vista_previa[0]["filas"]:
        print("   ", " | ".join(str(v) for v in fila))
    print("Hallazgos:")
    for h in resultado.hallazgos:
        print(f"    {h['ubicacion']['celda']:<5} {h['marcador'] or '(informativo)':<18} {h['categoria']:<16} "
              f"nivel {h['nivel']:<6} {'REVISAR' if h['revisar'] else ''}")
    for aviso in resultado.limitaciones:
        print("Limitación:", aviso)

print("=" * 70)
print(f"Abre la carpeta {carpeta} para comparar los originales con las copias protegidas.")
