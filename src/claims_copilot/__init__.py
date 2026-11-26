"""Copiloto de siniestros para una aseguradora de hogar y auto."""

import os

# NumPy (vía OpenBLAS) reserva memoria por cada hilo de CPU; en equipos con poca
# RAM eso falla. Nuestras operaciones vectoriales son diminutas: un hilo basta.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

__version__ = "0.1.0"
