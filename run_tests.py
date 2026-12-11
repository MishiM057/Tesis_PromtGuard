"""Ejecuta las pruebas sin pytest (útil si pytest no está instalado). Con pytest basta escribir: pytest"""
import importlib
import pathlib
import sys
import traceback

raiz = pathlib.Path(__file__).parent
sys.path[:0] = [str(raiz / "src"), str(raiz / "tests")]
ok = fallas = 0
for archivo in sorted((raiz / "tests").glob("test_*.py")):
    modulo = importlib.import_module(archivo.stem)
    for nombre in sorted(n for n in dir(modulo) if n.startswith("test_")):
        try:
            getattr(modulo, nombre)()
            ok += 1
        except Exception:
            fallas += 1
            print(f"FALLA {archivo.stem}.{nombre}")
            traceback.print_exc(limit=2)
print(f"{ok} pruebas correctas, {fallas} fallidas")
sys.exit(1 if fallas else 0)
