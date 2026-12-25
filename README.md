# PromptGuard Ecuador: prototipo de detección de datos personales en prompts

Prototipo para detectar datos personales e información sensible en prompts escritos en español, antes de compartirlos con herramientas de IA generativa. Este repositorio corresponde a la **fase 3 de la metodología** (implementación de los mecanismos de detección).

## Estado de esta entrega

| Componente | Estado | Módulo |
|---|---|---|
| Estructura común de hallazgos | Implementado | `modelos.py` |
| Validadores (Módulo 10, RUC, Luhn, prefijos, teléfonos, entropía) | Implementado y probado | `validadores.py` |
| Detección por reglas y expresiones regulares | Implementado y probado | `reglas.py` |
| Normalización de texto y contexto de palabras | Implementado y probado | `contexto.py` |
| Detección NER (RoBERTa-bne / BERTIN) | Implementado; probado con un detector simulado (falta probar el modelo real) | `ner.py` |
| Integración híbrida (reglas I1 a I8) | Implementado y probado | `integracion.py` |
| Niveles de riesgo, agravantes y advertencias | Implementado y probado | `riesgo.py` |
| Marcadores (M1 a M7) y texto protegido | Implementado y probado | `enmascaramiento.py` |
| Motor de análisis de prompts | Implementado y probado (escenarios E1 a E6 y E10) | `motor.py` |
| Archivos CSV y XLSX (escenarios E7, E8 y E9) | Implementado y probado | `archivos.py` |
| API REST (FastAPI): texto y archivos | Implementada y probada en modo reglas | `api.py` |
| Imagen de Docker | Escrita; falta construirla | `Dockerfile` |
| Interfaz web (React) | Pendiente | `frontend/` |

## Estructura

```
promptguard/
├── config/
│   └── reglas.json          # palabras clave, diccionario sensible y vínculos (editable sin tocar el código)
├── src/promptguard/
│   ├── __init__.py
│   ├── modelos.py           # clase Hallazgo y valores de confianza por certeza
│   ├── validadores.py       # algoritmos de validación
│   ├── contexto.py          # normalización y ventana de palabras alrededor de un hallazgo
│   └── reglas.py            # detectores por reglas y resolución de solapes
├── tests/
│   ├── test_validadores.py
│   ├── test_contexto.py
│   └── test_reglas.py
├── pytest.ini
└── requirements.txt
```

## Prueba rápida

```bash
python demo.py            # un prompt original, su versión protegida y los hallazgos
python demo_archivos.py   # crea la carpeta "ejemplos" con un Excel y un CSV y sus copias protegidas
python -m pytest          # ejecuta las 79 pruebas
uvicorn promptguard.api:app --app-dir src --reload   # enciende la API en http://localhost:8000/docs
```

## Cómo ejecutar las pruebas

```bash
python -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest
```

## Decisiones de diseño

- **Un solo hallazgo por fragmento.** Si dos detectores coinciden en el mismo rango, gana el de mayor prioridad. El orden está en `detectar_reglas`: credenciales, correos, teléfonos, RUC, cédulas, tarjetas, pasaportes, cuentas y datos sensibles.
- **Teléfono frente a cédula.** Un número de diez dígitos que empieza por `09` puede ser cédula válida o un móvil. La regla está en `reglas._resolver_movil_o_cedula` y prioriza la palabra de contexto. Sin contexto, se enmascara como cédula porque tiene mayor impacto, y se marca como ambiguo.
- **Certeza y confianza.** Cada hallazgo tiene una certeza (ALTA, MEDIA o BAJA) y una confianza numérica. Los valores de `CONFIANZA` en `modelos.py` son iniciales y se calibrarán con el conjunto de desarrollo.
- **Sin valores originales en los logs.** Los hallazgos guardan el fragmento solo para la sustitución posterior. El módulo no escribe nada en disco ni registra el texto analizado.

## Limitaciones conocidas

- El Módulo 10 valida la forma de la cédula, pero no confirma que la persona exista. Un número puede pasar la validación sin pertenecer a nadie.
- El RUC se valida solo para personas naturales (sufijo `001`). Los RUC de sociedades tienen otra estructura y no se detectan.
- La tarjeta se considera ALTA cuando pasa Luhn y el prefijo de red, lo que puede generar falsos positivos con números de 16 dígitos sin contexto. Se medirá en la fase de evaluación.
- La ventana de contexto es de palabras, no de oraciones. Es una aproximación.
- La lista de datos sensibles de `config/reglas.json` es una semilla pequeña; debe ampliarse y revisarse con criterio clínico y jurídico antes de usarse.
- En los archivos solo se analizan las celdas de texto y de números enteros. Los decimales, fechas y fórmulas no se tocan; las fórmulas se informan como no procesadas.
- La primera fila con datos se toma como encabezado si no tiene números, correos ni hallazgos. Un título encima de los encabezados reales impide reconocerlos.
- Al reescribir un CSV, las comillas se conservan solo donde son necesarias.
- Los nombres de personas solo se detectan con el componente NER. Sin el modelo instalado, el modo híbrido no puede usarse y la API trabaja en modo `reglas`.
- Un término sensible sin vínculo con una persona (por ejemplo, “la diabetes es común”) se muestra como informativo y no se enmascara, como indica la Tabla 12.
- “María López” y “María” se tratan como valores distintos: no se resuelven correferencias.

## Cómo usar el modelo NER real

1. Instalar `transformers` y `torch` (ver `requirements.txt`).
2. Descargar una sola vez el modelo `PlanTL-GOB-ES/roberta-base-bne-capitel-ner-plus` en una carpeta local.
3. Definir la variable `PROMPTGUARD_MODELO` con esa carpeta y ejecutar `uvicorn promptguard.api:app --app-dir src`.
