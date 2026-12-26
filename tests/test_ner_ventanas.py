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
