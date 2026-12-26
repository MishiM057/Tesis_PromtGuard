"""Descarga el modelo NER una sola vez en la carpeta modelos/ner.

Ejecutar:  python descargar_modelo.py
"""
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

MODELO = "bertin-project/bertin-base-ner-conll2002-es"
destino = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "modelos" / "ner"

# Configuración, vocabulario y pesos en formato safetensors (sin la copia duplicada en .bin).
snapshot_download(MODELO, local_dir=destino, allow_patterns=["*.json", "*.txt", "*.safetensors"])
print(f"Modelo {MODELO} guardado en: {destino.resolve()}")
