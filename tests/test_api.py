"""Pruebas de la API. Necesitan fastapi, httpx y python-multipart; si faltan, estas pruebas no hacen nada."""
import base64
import os

os.environ.pop("PROMPTGUARD_MODELO", None)     # las pruebas usan solo reglas, sin modelo NER

try:
    from fastapi.testclient import TestClient

    from promptguard.api import app
    cliente = TestClient(app)
except ImportError:                             # FastAPI o httpx no están instalados
    cliente = None


def test_salud():
    if cliente is None:
        return
    r = cliente.get("/api/salud")
    assert r.status_code == 200 and r.json()["modo_predeterminado"] == "reglas"


def test_analizar_texto_sin_modo_usa_reglas():
    if cliente is None:
        return
    r = cliente.post("/api/analizar", json={"texto": "Mi cédula es 0102345675"})
    assert r.status_code == 200
    assert r.json()["texto_protegido"] == "Mi cédula es [CEDULA]"
    assert r.headers["cache-control"] == "no-store"


def test_subir_csv_devuelve_copia_protegida():
    if cliente is None:
        return
    r = cliente.post("/api/analizar-archivo",
                     files={"archivo": ("clientes.csv", b"Cedula\n0102345675\n", "text/csv")})
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["nombre_salida"] == "clientes_protegido.csv"
    assert base64.b64decode(datos["archivo_base64"]) == b"Cedula\n[CEDULA]\n"


def test_errores_de_archivo():
    if cliente is None:
        return
    r = cliente.post("/api/analizar-archivo", files={"archivo": ("x.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 422 and "Formato" in r.json()["detail"]
    r = cliente.post("/api/analizar-archivo", files={"archivo": ("g.csv", b"a" * (5 * 1024 * 1024 + 1), "text/csv")})
    assert r.status_code == 413


def test_modo_ner_sin_modelo_da_error_claro():
    if cliente is None:
        return
    r = cliente.post("/api/analizar", json={"texto": "Hola Juan", "modo": "ner"})
    assert r.status_code == 422 and "NER" in r.json()["detail"]
