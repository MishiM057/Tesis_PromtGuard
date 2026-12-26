"""Prueba el modelo NER real con nombres que no están en ninguna lista.

Ejecutar:  python probar_modelo.py
"""
import os
import sys
import time
from pathlib import Path

raiz = Path(__file__).parent
sys.path.insert(0, str(raiz / "src"))

from promptguard.motor import analizar  # noqa: E402
from promptguard.ner import DetectorTransformers  # noqa: E402

ruta = os.environ.get("PROMPTGUARD_MODELO", str(raiz / "modelos" / "ner"))
inicio = time.perf_counter()
detector = DetectorTransformers(ruta)
print(f"Modelo cargado en {time.perf_counter() - inicio:.1f} s")

frases = [
    "Hola, me llamo Carolina Andrade y trabajo en el Ministerio de Salud en Quito.",
    "La Ing. Patricia Guamán aprobó el informe de Diego Salazar.",
    "Envía el contrato a Byron Chiluisa, cédula 0102345675, celular 0991234567.",
    "Redacta un correo formal para pedir una reunión el lunes.",
]
for texto in frases:
    t = time.perf_counter()
    r = analizar(texto, modo="hibrido", detector_ner=detector)
    print(f"\n{texto}\n  -> {r.texto_protegido}")
    print(f"     nivel {r.nivel_global}, {(time.perf_counter() - t) * 1000:.0f} ms")
    for h in r.hallazgos:
        estado = h["marcador"] if h["enmascarado"] else "(informativo)"
        print(f"     {h['categoria']:<12} {'+'.join(h['metodos']):<12} confianza {h['confianza']:<6} {estado}")

# Texto largo: obliga a dividirlo en varias ventanas de 400 tokens.
repeticiones = 150
largo = " ".join(["El cliente Mario Cevallos pidió revisar su cuenta."] * repeticiones)
t = time.perf_counter()
r = analizar(largo, modo="hibrido", detector_ner=detector)
nombres = sum(h["categoria"] == "NOMBRE" for h in r.hallazgos)
print(f"\nTexto largo de {len(largo)} caracteres: {nombres} de {repeticiones} nombres detectados, "
      f"{time.perf_counter() - t:.1f} s")
