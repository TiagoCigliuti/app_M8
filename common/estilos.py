"""
common/estilos.py — Apariencia común a todas las páginas.

- configurar_pagina(): st.set_page_config + CSS (debe ser lo PRIMERO de cada página).
- encabezado(): título de la página con la franja negra y amarilla.
El CSS incluye reglas @media print: al imprimir se ocultan el menú lateral y los
botones, para que la hoja muestre solo el contenido.
"""
import streamlit as st

NEGRO, AMARILLO, GRIS = "#141414", "#FFCB04", "#8A8A8A"

CSS = f"""
<style>
  .block-container {{ padding-top: 2rem; }}
  .franja {{ background: {NEGRO}; color: #FFF; padding: 12px 18px; border-left: 8px solid {AMARILLO};
            border-radius: 4px; margin-bottom: 14px; }}
  .franja h1 {{ color: #FFF; font-size: 1.7rem; margin: 0; padding: 0; }}
  .franja p {{ color: {AMARILLO}; margin: 2px 0 0; font-size: .92rem; }}
  [data-testid="stMetric"] {{ background: #F4F4F4; border-left: 5px solid {AMARILLO};
            padding: 8px 12px; border-radius: 4px; }}
  .fuente {{ font-size: .8rem; color: {GRIS}; }}
  @media print {{
    [data-testid="stSidebar"], [data-testid="stHeader"], [data-testid="stToolbar"],
    .stButton, .stDownloadButton, iframe, .no-imprimir {{ display: none !important; }}
    .block-container {{ padding: 0 !important; max-width: 100% !important; }}
    .franja {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  }}
</style>
"""


def num(valor, decimales: int = 0) -> str:
    """Número en formato español: 9.487 / 18,4 (punto de miles, coma decimal)."""
    if valor is None or valor != valor:          # None o NaN
        return "–"
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def configurar_pagina(titulo: str, icono: str = "⚽"):
    """Configuración de la pestaña del navegador + estilos. Llamar al inicio de cada página."""
    st.set_page_config(page_title=f"{titulo} · GPS Peñarol", page_icon=icono, layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)


def encabezado(titulo: str, subtitulo: str = ""):
    st.markdown(f'<div class="franja"><h1>{titulo}</h1><p>{subtitulo}</p></div>',
                unsafe_allow_html=True)
