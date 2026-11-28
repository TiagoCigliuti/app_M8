"""
models/sqlite.py — FUENTE 1: base SQLite con el GPS de partidos (anonimizado).

Todas las lecturas pasan por `consultar()`, que:
  - usa parámetros "?" (nunca se arma el SQL pegando texto -> sin inyección SQL)
  - guarda el resultado en la caché de Streamlit (st.cache_data): si dos usuarios
    o dos recargas piden lo mismo, la base no se vuelve a consultar.
"""
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

from common.config import CACHE_TTL_SQL

RUTA_DB = Path(__file__).resolve().parent.parent / "data" / "gps_penarol.db"


def get_connection():
    """Conexión de solo lectura a la base (la app no modifica los datos GPS)."""
    if not RUTA_DB.exists():
        raise FileNotFoundError("No se encontró data/gps_penarol.db. Ejecutá: python data/init_db.py")
    return sqlite3.connect(f"file:{RUTA_DB.as_posix()}?mode=ro", uri=True)


@st.cache_data(ttl=CACHE_TTL_SQL, show_spinner=False)
def consultar(query: str, params: tuple = ()) -> pd.DataFrame:
    """Ejecuta una consulta SELECT y devuelve un DataFrame (con caché de 1 hora)."""
    with get_connection() as con:
        return pd.read_sql_query(query, con, params=params)


def execute_query(query: str, params: tuple = ()):
    """Consulta SIN caché, para el login (siempre debe leer el dato actual)."""
    with get_connection() as con:
        return con.execute(query, params).fetchall()
