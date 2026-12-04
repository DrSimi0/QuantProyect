import os
import sys

# Permite importar el paquete `src` desde los tests sin instalar nada
RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)
