# Etapa 1: compilar la página web.
FROM node:22-slim AS pagina
WORKDIR /pagina
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Etapa 2: backend, modelo y página compilada.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Primero las librerías: esta capa se reutiliza mientras requirements no cambie.
COPY requirements.txt requirements-ner.txt ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt -r requirements-ner.txt

# El modelo NER se descarga una sola vez, al construir la imagen.
COPY descargar_modelo.py .
RUN python descargar_modelo.py /app/modelos/ner

COPY config/ config/
COPY src/ src/
COPY --from=pagina /pagina/dist frontend/dist

# Sin descargas durante la ejecución.
ENV PROMPTGUARD_MODELO=/app/modelos/ner \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

RUN useradd --create-home promptguard
USER promptguard

EXPOSE 8000
CMD ["uvicorn", "promptguard.api:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
