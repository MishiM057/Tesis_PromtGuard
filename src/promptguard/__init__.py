"""PromptGuard Ecuador: detección de datos personales en prompts y archivos."""
from .archivos import ErrorArchivo, ResultadoArchivo, analizar_archivo
from .modelos import Hallazgo
from .motor import ErrorEntrada, Resultado, analizar
from .reglas import detectar_reglas

__version__ = "0.3.0"
__all__ = ["Hallazgo", "ErrorEntrada", "ErrorArchivo", "Resultado", "ResultadoArchivo",
           "analizar", "analizar_archivo", "detectar_reglas", "__version__"]
