"""API REST con FastAPI (sección 6.2 del documento).

Ejecutar:  uvicorn promptguard.api:app --app-dir src
Modelo NER: definir la variable de entorno PROMPTGUARD_MODELO con la carpeta local del modelo.
Sin esa variable, la API funciona solo en modo "reglas".
"""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from .motor import LIMITE_CARACTERES, ErrorEntrada, analizar

app = FastAPI(title="PromptGuard Ecuador", version="0.2.0")
_detector = None


def obtener_detector():
    """Carga el modelo una sola vez, la primera vez que se necesita."""
    global _detector
    ruta = os.environ.get("PROMPTGUARD_MODELO")
    if _detector is None and ruta:
        from .ner import DetectorTransformers
        _detector = DetectorTransformers(ruta)
    return _detector


class SolicitudPrompt(BaseModel):
    texto: str = Field(..., min_length=1, max_length=LIMITE_CARACTERES)
    modo: str = Field("hibrido", pattern="^(reglas|ner|hibrido)$")
    desmarcados: list[tuple[int, int]] = Field(default_factory=list)


@app.get("/api/salud")
def salud() -> dict:
    return {"estado": "ok", "modelo_ner": bool(os.environ.get("PROMPTGUARD_MODELO"))}


@app.post("/api/analizar")
def analizar_prompt(solicitud: SolicitudPrompt, respuesta: Response) -> dict:
    respuesta.headers["Cache-Control"] = "no-store"
    try:
        resultado = analizar(solicitud.texto, solicitud.modo, obtener_detector(),
                             desmarcados=solicitud.desmarcados)
    except ErrorEntrada as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return resultado.a_diccionario()
