"""
common/config.py — Configuración de la app leída del archivo .env (si existe).

El .env NO tiene secretos: solo parámetros. Los secretos (credenciales de la API de
VALD y el mapa de perfiles) van en .streamlit/secrets.toml, que Streamlit carga solo
y que en Streamlit Cloud se completa en "Settings > Secrets". Si el .env no está
(por ejemplo en Streamlit Cloud, porque no se sube a GitHub), se usan los valores por defecto.
"""
import os
from pathlib import Path

RUTA_ENV = Path(__file__).resolve().parent.parent / ".env"


def _cargar_env(ruta: Path) -> None:
    """Lector mínimo de .env (CLAVE=valor por línea; # = comentario). Sin librerías extra."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            clave, valor = linea.split("=", 1)
            os.environ.setdefault(clave.strip(), valor.strip().strip('"'))


_cargar_env(RUTA_ENV)

CACHE_TTL_SQL = int(os.getenv("CACHE_TTL_SQL", "3600"))            # segundos (1 hora)
CACHE_TTL_VALD_TESTS = int(os.getenv("CACHE_TTL_VALD_TESTS", "21600"))  # lista de tests: 6 horas
VALD_HILOS = int(os.getenv("VALD_HILOS", "6"))                      # descargas en paralelo
VALD_DESDE = os.getenv("VALD_DESDE", "2025-01-01T00:00:00Z")        # tests desde esta fecha
