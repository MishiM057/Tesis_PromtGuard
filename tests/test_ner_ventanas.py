"""Comprueba la división en ventanas sin cargar el modelo: el tokenizador y el modelo se simulan."""
import re

from promptguard.ner import DetectorTransformers, entidades_a_hallazgos


class TokenizadorFalso:
    """Un token por palabra, con sus posiciones en el texto."""

    def __call__(self, texto, **_):
        return {"offset_mapping": [m.span() for m in re.finditer(r"\S+", texto)]}


class ModeloFalso:
    """Encuentra 'Mario Cevallos' como persona, igual que lo haría el pipeline de Transformers."""

    def __init__(self):
        self.llamadas = 0

    def __call__(self, texto):
        self.llamadas += 1
        return [{"entity_group": "PER", "start": m.start(), "end": m.end(), "score": 0.99}
                for m in re.finditer(r"Mario Cevallos", texto)]


def detector_falso(max_tokens=40, solape=10):
    d = DetectorTransformers.__new__(DetectorTransformers)   # sin ejecutar __init__, que carga el modelo
    d.tokenizer, d._pipeline, d.max_tokens, d.solape = TokenizadorFalso(), ModeloFalso(), max_tokens, solape
    return d


def test_texto_largo_no_pierde_ni_duplica_nombres():
    texto = " ".join(["El cliente Mario Cevallos pidió revisar su cuenta."] * 30)   # 240 tokens
    d = detector_falso()
    hallazgos = entidades_a_hallazgos(texto, d.detectar(texto))
    assert d._pipeline.llamadas > 1                                   # sí se dividió en ventanas
    assert len(hallazgos) == 30 and all(h.fragmento == "Mario Cevallos" for h in hallazgos)


def test_texto_corto_usa_una_sola_ventana():
    d = detector_falso()
    assert d._ventanas("Hola Mario Cevallos") == [(0, 19)]


def test_texto_sin_letras_no_ejecuta_el_modelo():
    d = detector_falso()
    assert d.detectar("0102345675") == [] and d._pipeline.llamadas == 0


# ---------- Análisis por lotes (celdas de un archivo) ----------

class ModeloPorLotes(ModeloFalso):
    """Como el pipeline real: acepta un texto o una lista de textos con batch_size."""

    def __init__(self):
        super().__init__()
        self.lotes = 0

    def __call__(self, texto, batch_size=None):
        if isinstance(texto, list):
            self.lotes += 1
            return [ModeloFalso.__call__(self, t) for t in texto]
        return ModeloFalso.__call__(self, texto)


def test_lote_da_lo_mismo_que_uno_por_uno():
    textos = ["Cliente: Mario Cevallos", "1234", "Quito", "Cliente: Mario Cevallos y Mario Cevallos"]
    d = detector_falso(max_tokens=400)
    d._pipeline = ModeloPorLotes()
    assert d.detectar_lote(textos) == [d.detectar(t) for t in textos]


def test_archivo_pasa_las_celdas_al_modelo_en_lotes():
    from ayudas import crear_xlsx, leer_xlsx
    from promptguard.archivos import analizar_archivo
    filas = [["Cliente", "Ciudad"]] + [["Mario Cevallos", "Quito"]] * 100
    d = detector_falso(max_tokens=400)
    d._pipeline = ModeloPorLotes()
    r = analizar_archivo(crear_xlsx({"Hoja1": filas}), "clientes.xlsx", modo="hibrido", detector_ner=d)
    assert d._pipeline.lotes == 1                 # una sola llamada para las 200 celdas
    assert d._pipeline.llamadas == 2 + 2          # 2 del encabezado + 2 textos distintos dentro del lote
    assert all(f[0] == "[NOMBRE]" for f in leer_xlsx(r.contenido)["Hoja1"][1:])
