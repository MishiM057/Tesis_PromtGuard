"""Evalúa el prototipo con los datos de la Tabla 17: precisión, exhaustividad, F1, fuga y tiempos.

Ejecutar:  python evaluacion/evaluar.py                  (grupo de desarrollo)
           python evaluacion/evaluar.py --grupo prueba   (solo para la medición final)

Si existe la carpeta modelos/ner (o la variable PROMPTGUARD_MODELO), se evalúan los modos reglas,
ner e híbrido; si no, solo reglas. Los resultados quedan en evaluacion/resultados/.
"""
import argparse
import csv
import io
import json
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from openpyxl import load_workbook  # noqa: E402

from promptguard.archivos import analizar_archivo  # noqa: E402
from promptguard.motor import analizar  # noqa: E402

DATOS = RAIZ / "evaluacion" / "datos"
RESULTADOS = RAIZ / "evaluacion" / "resultados"
CATEGORIAS = ["NOMBRE", "CEDULA", "RUC", "PASAPORTE", "CORREO", "CONTACTO",
              "DATO_FINANCIERO", "CREDENCIAL", "INFORMACION_SENSIBLE"]


def cargar_detector():
    ruta = os.environ.get("PROMPTGUARD_MODELO") or (RAIZ / "modelos" / "ner")
    if not Path(ruta).is_dir():
        return None
    from promptguard.ner import DetectorTransformers
    return DetectorTransformers(str(ruta))


# ---------------------------------------------------------------- comparación

def emparejar(oro, predichos, relajado):
    """Cuenta aciertos uno a uno. Estricto: mismo rango y categoría. Relajado: misma categoría
    y al menos la mitad del dato correcto cubierta por el predicho."""
    libres = list(predichos)
    aciertos = []
    for g in oro:
        for p in libres:
            if p["cat"] != g["cat"] or p["zona"] != g["zona"]:
                continue
            if relajado:
                cruce = min(g["fin"], p["fin"]) - max(g["ini"], p["ini"])
                valido = cruce >= 0.5 * (g["fin"] - g["ini"])
            else:
                valido = (p["ini"], p["fin"]) == (g["ini"], g["fin"])
            if valido:
                aciertos.append(g["cat"])
                libres.remove(p)
                break
    return aciertos


def protegido(g, predichos):
    """Un dato está protegido si los marcadores cubren todos sus caracteres, sea cual sea la categoría."""
    cubiertos = set()
    for p in predichos:
        if p["zona"] == g["zona"]:
            cubiertos.update(range(max(p["ini"], g["ini"]), min(p["fin"], g["fin"])))
    return len(cubiertos) == g["fin"] - g["ini"]


class Conteo:
    def __init__(self):
        self.oro, self.predichos = Counter(), Counter()
        self.estricto, self.relajado = Counter(), Counter()
        self.fugas = self.total = 0

    def agregar(self, oro, predichos):
        self.oro.update(g["cat"] for g in oro)
        self.predichos.update(p["cat"] for p in predichos)
        self.estricto.update(emparejar(oro, predichos, relajado=False))
        self.relajado.update(emparejar(oro, predichos, relajado=True))
        self.total += len(oro)
        self.fugas += sum(not protegido(g, predichos) for g in oro)

    def metricas(self, categorias):
        tabla = {}
        for c in categorias + ["TOTAL"]:
            filtro = categorias if c == "TOTAL" else [c]
            o = sum(self.oro[k] for k in filtro)
            p = sum(self.predichos[k] for k in filtro)
            fila = {"correctos": o, "predichos": p}
            for criterio, aciertos in (("estricto", self.estricto), ("relajado", self.relajado)):
                a = sum(aciertos[k] for k in filtro)
                pr = a / p if p else 0.0
                ex = a / o if o else 0.0
                f1 = 2 * pr * ex / (pr + ex) if pr + ex else 0.0
                fila[criterio] = {"precision": round(pr, 4), "exhaustividad": round(ex, 4), "f1": round(f1, 4)}
            tabla[c] = fila
        tabla["TOTAL"]["tasa_fuga"] = round(self.fugas / self.total, 4) if self.total else 0.0
        return tabla


def resumen_tiempos(ms):
    return {"mediana_ms": round(statistics.median(ms), 1),
            "p95_ms": round(statistics.quantiles(ms, n=20)[18], 1) if len(ms) >= 20 else round(max(ms), 1)}


# ---------------------------------------------------------------- prompts

def evaluar_prompts(prompts, modo, detector, categorias, errores):
    conteo, tiempos, modificados = Conteo(), [], 0
    negativos = [p for p in prompts if p["negativo"]]
    for p in prompts:
        inicio = time.perf_counter()
        r = analizar(p["texto"], modo=modo, detector_ner=detector)
        tiempos.append((time.perf_counter() - inicio) * 1000)
        oro = [{"cat": e["categoria"], "ini": e["inicio"], "fin": e["fin"], "zona": 0}
               for e in p["entidades"] if e["categoria"] in categorias]
        predichos = [{"cat": h["categoria"], "ini": h["inicio"], "fin": h["fin"], "zona": 0}
                     for h in r.hallazgos if h["enmascarado"] and h["categoria"] in categorias]
        conteo.agregar(oro, predichos)
        if p["negativo"] and r.texto_protegido != p["texto"]:
            modificados += 1
        faltan = [g for g in oro if (g["ini"], g["fin"], g["cat"]) not in {(x["ini"], x["fin"], x["cat"]) for x in predichos}]
        sobran = [x for x in predichos if (x["ini"], x["fin"], x["cat"]) not in {(g["ini"], g["fin"], g["cat"]) for g in oro}]
        if faltan or sobran:
            errores.append({"modo": modo, "id": p["id"], "texto": p["texto"],
                            "no_detectados": [(g["cat"], p["texto"][g["ini"]:g["fin"]]) for g in faltan],
                            "sobrantes": [(x["cat"], p["texto"][x["ini"]:x["fin"]]) for x in sobran]})
    resultado = conteo.metricas(categorias)
    resultado["negativos_modificados"] = f"{modificados}/{len(negativos)}"
    resultado["tiempos"] = resumen_tiempos(tiempos)
    return resultado


# ---------------------------------------------------------------- archivos

def forma(contenido, d):
    """Hojas, filas por hoja y cantidad de fórmulas: lo que debe conservarse en la copia protegida."""
    if d["tipo"] == "csv":
        filas = list(csv.reader(io.StringIO(contenido.decode(d["codificacion"]), newline=""), delimiter=d["delimitador"]))
        return {"CSV": [len(f) for f in filas]}, 0
    libro = load_workbook(io.BytesIO(contenido))
    hojas = {h.title: [len(f) for f in h.iter_rows()] for h in libro.worksheets}
    formulas = sum(c.data_type == "f" for h in libro.worksheets for f in h.iter_rows() for c in f)
    return hojas, formulas


def evaluar_archivos(modo, detector, categorias):
    conteo, tiempos, conservados = Conteo(), [], 0
    archivos = [json.loads(linea) for linea in open(DATOS / "archivos.jsonl", encoding="utf-8")]
    for d in archivos:
        contenido = (DATOS / "archivos" / d["archivo"]).read_bytes()
        inicio = time.perf_counter()
        r = analizar_archivo(contenido, d["archivo"], modo=modo, detector_ner=detector)
        tiempos.append((time.perf_counter() - inicio) * 1000)
        oro = [{"cat": e["categoria"], "ini": e["inicio"], "fin": e["fin"], "zona": (e["hoja"], e["celda"])}
               for e in d["entidades"] if e["categoria"] in categorias]
        predichos = [{"cat": h["categoria"], "ini": h["inicio"], "fin": h["fin"],
                      "zona": (h["ubicacion"]["hoja"], h["ubicacion"]["celda"])}
                     for h in r.hallazgos if h["enmascarado"] and h["categoria"] in categorias]
        conteo.agregar(oro, predichos)
        conservados += forma(contenido, d) == forma(r.contenido, d)
    resultado = conteo.metricas(categorias)
    resultado["estructura_conservada"] = f"{conservados}/{len(archivos)}"
    resultado["tiempos"] = resumen_tiempos(tiempos)
    return resultado


# ---------------------------------------------------------------- salida

def imprimir(titulo, r, categorias):
    print(f"\n{titulo}")
    print(f"  {'Categoría':<22}{'Correctos':>10}{'P':>8}{'E':>8}{'F1':>8}   {'F1 relajado':>11}")
    for c in categorias + ["TOTAL"]:
        f, e = r[c], r[c]["estricto"]
        if not f["correctos"] and not f["predichos"]:
            continue                                               # categoría ausente en estos datos
        print(f"  {c:<22}{f['correctos']:>10}{e['precision']:>8.3f}{e['exhaustividad']:>8.3f}{e['f1']:>8.3f}"
              f"   {f['relajado']['f1']:>11.3f}")
    extras = {k: v for k, v in r.items() if k not in categorias + ["TOTAL"]}
    print(f"  Tasa de fuga: {r['TOTAL']['tasa_fuga']:.1%}   " + "   ".join(f"{k}: {v}" for k, v in extras.items()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--grupo", choices=["desarrollo", "prueba"], default="desarrollo")
    parser.add_argument("--sin-archivos", action="store_true", help="evalúa solo los prompts")
    args = parser.parse_args()

    detector = cargar_detector()
    modos = ["reglas", "ner", "hibrido"] if detector else ["reglas"]
    if not detector:
        print("Sin modelo NER (carpeta modelos/ner): solo se evalúa el modo reglas.")
    prompts = [p for p in map(json.loads, open(DATOS / "prompts.jsonl", encoding="utf-8")) if p["grupo"] == args.grupo]

    resultados, errores = {"grupo": args.grupo, "prompts": len(prompts)}, []
    for modo in modos:
        categorias = ["NOMBRE"] if modo == "ner" else CATEGORIAS    # el NER solo se compara en nombres
        resultados[f"prompts_{modo}"] = evaluar_prompts(prompts, modo, detector, categorias, errores)
        imprimir(f"PROMPTS ({args.grupo}, {len(prompts)}) - modo {modo}", resultados[f"prompts_{modo}"], categorias)
        if not args.sin_archivos:
            resultados[f"archivos_{modo}"] = evaluar_archivos(modo, detector, categorias)
            imprimir(f"ARCHIVOS (20) - modo {modo}", resultados[f"archivos_{modo}"], categorias)

    RESULTADOS.mkdir(exist_ok=True)
    (RESULTADOS / f"metricas_{args.grupo}.json").write_text(
        json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    (RESULTADOS / f"errores_{args.grupo}.jsonl").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in errores), encoding="utf-8", newline="\n")
    print(f"\nResultados en {RESULTADOS}: metricas_{args.grupo}.json y errores_{args.grupo}.jsonl")


if __name__ == "__main__":
    main()
