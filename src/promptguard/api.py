"""API REST con FastAPI (sección 6.2 del documento).

Ejecutar:   uvicorn promptguard.api:app --app-dir src --reload
Documentación interactiva:  http://localhost:8000/docs

Modelo NER: definir la variable de entorno PROMPTGUARD_MODELO con la carpeta local del modelo.
Sin esa variable, la API funciona solo en modo "reglas".
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .archivos import LIMITE_BYTES, ErrorArchivo, analizar_archivo
from .integracion import MODOS
from .motor import LIMITE_CARACTERES, ErrorEntrada, analizar

_detector = None


def obtener_detector():
    """Carga el modelo una sola vez y lo reutiliza en todas las peticiones."""
    global _detector
    ruta = os.environ.get("PROMPTGUARD_MODELO")
    if _detector is None and ruta:
        from .ner import DetectorTransformers
        _detector = DetectorTransformers(ruta)
    return _detector


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    obtener_detector()          # el modelo se carga al encender la API, no en la primera petición
    yield


app = FastAPI(title="PromptGuard Ecuador", version="0.3.0", lifespan=ciclo_de_vida)


def _modo(modo: str | None) -> str:
    """Si el cliente no elige modo, se usa el híbrido cuando hay modelo y, si no, solo reglas."""
    if modo is None or modo == "":
        return "hibrido" if os.environ.get("PROMPTGUARD_MODELO") else "reglas"
    if modo not in MODOS:
        raise HTTPException(status_code=422, detail=f"Modo desconocido: {modo!r}. Use uno de {MODOS}.")
    return modo


class SolicitudPrompt(BaseModel):
    texto: str = Field(..., min_length=1, max_length=LIMITE_CARACTERES)
    modo: str | None = Field(None, description="reglas, ner o hibrido. Vacío: el mejor disponible.")
    desmarcados: list[tuple[int, int]] = Field(default_factory=list)


@app.get("/api/salud")
def salud() -> dict:
    hay_modelo = bool(os.environ.get("PROMPTGUARD_MODELO"))
    return {"estado": "ok", "modelo_ner": hay_modelo, "modo_predeterminado": _modo(None)}


@app.post("/api/analizar")
def analizar_prompt(solicitud: SolicitudPrompt, respuesta: Response) -> dict:
    respuesta.headers["Cache-Control"] = "no-store"
    try:
        resultado = analizar(solicitud.texto, _modo(solicitud.modo), obtener_detector(),
                             desmarcados=solicitud.desmarcados)
    except ErrorEntrada as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return resultado.a_diccionario()


@app.post("/api/analizar-archivo")
async def analizar_archivo_subido(respuesta: Response,
                                  archivo: UploadFile = File(..., description="Archivo .csv o .xlsx (máximo 5 MB)"),
                                  modo: str | None = Form(None),
                                  prompt: str | None = Form(None, description="Prompt opcional que acompaña al archivo")) -> dict:
    """Devuelve el resumen del análisis y la copia protegida codificada en base64 (campo archivo_base64)."""
    respuesta.headers["Cache-Control"] = "no-store"
    if prompt and len(prompt) > LIMITE_CARACTERES:
        raise HTTPException(status_code=422, detail="El prompt supera el límite de 20.000 caracteres.")
    contenido = await archivo.read(LIMITE_BYTES + 1)   # se lee como máximo un byte más del límite
    try:
        resultado = await run_in_threadpool(analizar_archivo, contenido, archivo.filename or "", _modo(modo),
                                            obtener_detector(), None, prompt)
    except ErrorArchivo as error:
        raise HTTPException(status_code=error.codigo, detail=str(error)) from None
    except ErrorEntrada as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return resultado.a_diccionario()


# La página compilada (npm run build) se entrega desde la misma API: una sola dirección y sin CORS.
# Va al final para que las rutas /api y /docs tengan prioridad.
_PAGINA = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _PAGINA.is_dir():
    app.mount("/", StaticFiles(directory=_PAGINA, html=True), name="pagina")
