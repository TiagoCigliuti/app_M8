"""
common/componentes.py — Piezas de interfaz que se repiten en varias páginas.
"""
import pandas as pd
import requests
import streamlit as st

from controllers import datos_controller as dc
from models.vald_api import ErrorVALD

TEMPORADAS = {"2026": [2026], "2025": [2025], "2025 + 2026": [2025, 2026]}


def selector_temporada(clave: str, columna=st) -> list[int]:
    elegido = columna.segmented_control("Temporada", list(TEMPORADAS), default="2026", key=clave)
    return TEMPORADAS[elegido or "2026"]


def cargar_cmj(jugador: str) -> pd.DataFrame:
    """CMJ del jugador desde la API de VALD, con barra de progreso y errores claros (sin romper la página)."""
    barra = st.progress(0.0, text="Consultando sus saltos en VALD…")
    try:
        cmj, errores = dc.cmj_jugador(jugador, progreso=lambda p: barra.progress(p, text="Consultando sus saltos en VALD…"))
    except ErrorVALD as e:
        barra.empty()
        st.error(f"No se pudo consultar VALD: {e}")
        return pd.DataFrame()
    except requests.RequestException as e:
        barra.empty()
        st.error(f"VALD no respondió ({type(e).__name__}). Probá recargar en unos minutos.")
        return pd.DataFrame()
    barra.empty()
    if errores:
        st.warning(f"Algunos tests no se pudieron descargar ({', '.join(errores)}); se muestran los demás.")
    return cmj


def cargar_cmj_equipo(temporada: int) -> pd.DataFrame:
    barra = st.progress(0.0, text=f"Consultando el CMJ del equipo {temporada} en VALD (la 1.ª vez tarda ~1-2 min)…")
    try:
        cmj, errores = dc.cmj_equipo(temporada, progreso=lambda p: barra.progress(
            p, text=f"Consultando el CMJ del equipo {temporada} en VALD… {p:.0%}"))
    except (ErrorVALD, requests.RequestException) as e:
        barra.empty()
        st.error(f"No se pudo consultar VALD: {e}")
        return pd.DataFrame()
    barra.empty()
    if errores:
        st.warning(f"Algunos tests no se pudieron descargar ({', '.join(errores)}).")
    return cmj


def cargar_cmj_equipo_periodo(temporadas) -> pd.DataFrame:
    """CMJ del plantel en una o varias temporadas (usa la misma caché que la página Equipo)."""
    partes = [cargar_cmj_equipo(t) for t in temporadas]
    partes = [p for p in partes if not p.empty]
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()


def jugador_o_detener(jugador):
    if not jugador:
        st.info("Elegí un jugador en el menú lateral.")
        st.stop()
    return jugador
