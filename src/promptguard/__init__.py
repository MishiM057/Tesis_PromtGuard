"""PromptGuard Ecuador: detección de datos personales en prompts."""
from .modelos import Hallazgo
from .motor import ErrorEntrada, Resultado, analizar
from .reglas import detectar_reglas

__version__ = "0.2.0"
__all__ = ["Hallazgo", "ErrorEntrada", "Resultado", "analizar", "detectar_reglas", "__version__"]
