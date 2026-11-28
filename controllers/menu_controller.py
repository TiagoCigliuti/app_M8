"""
controllers/menu_controller.py — Menú lateral propio (solo después del login).

El menú automático de Streamlit está desactivado en .streamlit/config.toml
(showSidebarNavigation = false) para que las páginas no se vean antes de
iniciar sesión. Acá se arma con st.page_link.

- Rol "jugador": ve su código y las páginas; no puede elegir otro jugador.
- Rol "staff": además tiene un selector de jugador (vale para todas las páginas).
"""
import streamlit as st

import models.sqlite as db

PAGINAS = [
    ("home.py", "Inicio", "🏠"),
    ("pages/mis_partidos.py", "Partidos", "📅"),
    ("pages/mi_saltabilidad.py", "Saltabilidad (CMJ)", "🦘"),
    ("pages/equipo.py", "Equipo", "👥"),
]


class MenuController:
    @staticmethod
    def _selector_staff():
        # Posición habitual de cada jugador (la más frecuente). Sin conteo de partidos: ese número
        # depende de los filtros de cada página y confundía al compararlo con las tarjetas.
        jugadores = db.consultar("""
            SELECT jugador, linea, COUNT(*) AS n FROM registros WHERE minutos > 0
            GROUP BY jugador, linea ORDER BY jugador, n DESC""")
        habitual = jugadores.dropna(subset=["linea"]).drop_duplicates("jugador").set_index("jugador")["linea"]
        nombres = {"ZAG": "Zaguero", "LAT": "Lateral", "VOL": "Volante", "EXT": "Extremo", "DEL": "Delantero"}
        opciones = sorted(jugadores["jugador"].unique())
        if st.session_state.get("jugador_sel") not in opciones:
            st.session_state["jugador_sel"] = opciones[0]
        # Streamlit borra el estado de un widget al cambiar de página: por eso la elección
        # se copia a "jugador_sel" (variable común de la sesión) y el widget se inicia con ella.
        st.selectbox("Jugador a consultar", opciones, index=opciones.index(st.session_state["jugador_sel"]),
                     key="_widget_jugador", format_func=lambda j: f"{j} · {nombres.get(habitual.get(j), 's/d')}",
                     on_change=lambda: st.session_state.update(jugador_sel=st.session_state["_widget_jugador"]))

    @staticmethod
    def generar_menu():
        es_staff = st.session_state.get("rol") == "staff"
        with st.sidebar:
            st.markdown("### ⚫🟡 Mi perfil condicional")
            st.caption("Peñarol · partidos y saltabilidad")
            if es_staff:
                st.write(f"Hola, **{st.session_state.get('nombre', '')}**")
                MenuController._selector_staff()
            else:
                st.write(f"Hola, **{st.session_state.get('jugador_propio', '')}** 👋")
            st.caption(f"Sesión iniciada: {st.session_state.get('inicio_sesion', '')}")
            st.divider()
            for ruta, etiqueta, icono in PAGINAS:
                st.page_link(ruta, label=etiqueta, icon=icono)
            st.divider()
            if st.button("Cerrar sesión", icon="🚪", width="stretch"):
                from controllers.login_controller import LoginController
                LoginController.cerrar_sesion()
            st.caption("Partidos: GPS STATSports · Saltos: VALD ForceDecks · Datos anonimizados.")
