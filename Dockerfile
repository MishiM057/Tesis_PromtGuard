# Imagen del prototipo PromptGuard Ecuador (backend). Construir:  docker build -t promptguard:0.3 .
# Ejecutar:  docker run --rm -p 8000:8000 promptguard:0.3
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Primero las librerías: esta capa se reutiliza mientras requirements no cambie.
COPY requirements.txt requirements-ner.txt ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt -r requirements-ner.txt

# El modelo NER se descarga una sola vez, al construir la imagen.
RUN python -c "from huggingface_hub import snapshot_download; \
snapshot_download('PlanTL-GOB-ES/roberta-base-bne-capitel-ner-plus', local_dir='/app/modelo')"

COPY config/ config/
COPY src/ src/

# Sin descargas durante la ejecución.
ENV PROMPTGUARD_MODELO=/app/modelo \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

RUN useradd --create-home promptguard
USER promptguard

EXPOSE 8000
CMD ["uvicorn", "promptguard.api:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
