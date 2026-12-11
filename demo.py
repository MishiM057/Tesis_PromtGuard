"""Demostración rápida sin modelo NER real.  Ejecutar:  python demo.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from promptguard.motor import analizar  # noqa: E402
from promptguard.ner import DetectorListaNombres  # noqa: E402

# Mientras no se instale el modelo, una lista fija de nombres simula el componente NER.
detector = DetectorListaNombres(["Juan Pérez", "María López"])

texto = ("Hola, soy Juan Pérez, mi cédula es 0102345675 y mi celular +593 99 123 4567. "
         "Envía el contrato a María López (maria.lopez@empresa.com). contraseña: Qx7!pLm29zT")
resultado = analizar(texto, modo="hibrido", detector_ner=detector)

print("ORIGINAL:\n ", texto)
print("\nPROTEGIDO:\n ", resultado.texto_protegido)
print("\nNIVEL GLOBAL:", resultado.nivel_global)
print("\nHALLAZGOS:")
for h in resultado.hallazgos:
    print(f"  {h['marcador'] or '(informativo)':<14} {h['categoria']:<12} nivel {h['nivel']:<6} "
          f"certeza {h['certeza']:<6} vista {h['vista']}")
print("\nADVERTENCIAS:")
for a in resultado.advertencias:
    print(f"  {a['grupo']}: {a['advertencia']} {a['recomendacion']}")
if "--json" in sys.argv:
    print(json.dumps(resultado.a_diccionario(), ensure_ascii=False, indent=2))
