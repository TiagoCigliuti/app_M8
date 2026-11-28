"""
home.py — Punto de entrada de la app (streamlit run home.py).

Login; con sesión iniciada, el INICIO del jugador (todo filtrado por la temporada elegida):
  - Partidos (Fuente 1, SQLite): partidos jugados, minutos, minutos por partido, titularidades
    y % de minutos sobre el total (barra).
  - Saltabilidad (Fuente 2, API VALD): último CMJ vs su promedio del período y máximo registrado.
  - Cada sección con su gráfico a todo el ancho; el detalle (tablas) en un desplegable.
El jugador ve sus propios datos; el staff ve los del jugador elegido en el menú.
"""
import pandas as pd
import streamlit as st

from common import graficos as g
from common.componentes import cargar_cmj, cargar_cmj_equipo_periodo, jugador_o_detener, selector_temporada
from common.estilos import configurar_pagina, encabezado, num
from common.exportar import barra_exportar
from common.pdf_generator import generar_pdf
from controllers import datos_controller as dc
from controllers.login_controller import LoginController

configurar_pagina("Inicio", "⚽")
LoginController.requerir_login()
jugador = jugador_o_detener(LoginController.jugador_actual())

titulo = f"Hola, {jugador}" if not LoginController.es_staff() else f"Perfil de {jugador}"
encabezado(titulo, "Tu resumen: minutos en partidos (GPS) y saltabilidad (CMJ)")

c_t, _ = st.columns([1.4, 3])
temporadas = selector_temporada("inicio_temp", c_t)
periodo = " + ".join(map(str, temporadas))
nombre_periodo = "histórico" if len(temporadas) > 1 else periodo

# ------------------------------------------------------------------ datos de las 2 fuentes
gps = dc.resumen_gps(jugador, temporadas)
partidos = dc.partidos_jugador(jugador, temporadas)
cmj = dc.filtrar_cmj(cargar_cmj(jugador), temporadas)
cmj_res = dc.resumen_cmj(cmj, "altura_cm") if not cmj.empty else {}

# ------------------------------------------------------------------ PARTIDOS (Fuente 1)
st.subheader("⚽ Partidos")
k1, k2, k3, k4 = st.columns(4)
k1.metric("Partidos jugados", gps["partidos"], help=f"De {gps['partidos_equipo']} partidos oficiales del equipo")
k2.metric("Minutos jugados", num(gps["minutos"]))
k3.metric("Minutos por partido", num(gps["minutos_por_partido"]), help="Promedio de minutos en los partidos que jugó")
k4.metric("Titular", f"{gps['titular']} de {gps['partidos']}")
pct = gps["pct_minutos"] if gps["pct_minutos"] == gps["pct_minutos"] else 0
st.progress(min(pct / 100, 1.0),
            text=f"**{num(pct, 1)}%** de los minutos disputados por el equipo en partidos oficiales "
                 f"({num(gps['minutos'])} de {num(gps['minutos_posibles'])})")
if not partidos.empty:
    st.markdown("**Minutos en cada partido**")
    st.plotly_chart(g.minutos_por_partido(partidos), width="stretch")
    st.caption("Amarillo = titular · gris = suplente · línea punteada = 90'.")

# ------------------------------------------------------------------ SALTABILIDAD (Fuente 2)
st.subheader("🦘 Saltabilidad (CMJ)")
if not cmj_res:
    st.info(f"No hay tests CMJ en {periodo}.")
else:
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"Último CMJ ({pd.to_datetime(cmj_res['fecha_ultimo']):%d/%m/%Y})",
              f"{num(cmj_res['ultimo'], 1)} cm", delta=f"{num(cmj_res['dif_pct'], 1)}% vs su promedio",
              help="Altura de salto (Imp-Mom): promedio de los saltos del último test del período")
    pct = dc.percentiles_cmj(cargar_cmj_equipo_periodo(temporadas), jugador, "altura_cm")
    ayuda_pct = (f"Percentil = % del plantel por debajo (jugadores con ≥ {dc.MIN_TESTS_PLANTEL} tests en el "
                 f"período: {pct['jugadores']}).")
    k2.metric(f"Promedio {nombre_periodo}", f"{num(cmj_res['promedio'], 1)} cm",
              delta=f"Percentil {num(pct['promedio_pct'])} del plantel", delta_color="off", delta_arrow="off",
              help=f"Promedio de sus {cmj_res['tests']} tests del período. {ayuda_pct}")
    k3.metric("Máximo registrado", f"{num(cmj_res['maximo'], 1)} cm",
              delta=f"Percentil {num(pct['maximo_pct'])} del plantel", delta_color="off", delta_arrow="off",
              help=f"Su mejor salto del período, comparado con el mejor salto de cada jugador. {ayuda_pct}")
    cmj_res.update(promedio_pct=pct["promedio_pct"], maximo_pct=pct["maximo_pct"])
    _, bajo_h, alto_h = dc.banda_habitual(cmj, "altura_cm")
    k4.metric("Tests", cmj_res["tests"],
              delta=f"Rango habitual: {num(bajo_h, 1)} – {num(alto_h, 1)} cm", delta_color="off", delta_arrow="off",
              help="Su rango habitual = media ± 1 desvío de sus tests (la franja amarilla del gráfico).")
    st.markdown("**Altura de salto en cada test**")
    media, bajo, alto = dc.banda_habitual(cmj, "altura_cm")
    fig = g.evolucion_cmj(cmj, "altura_cm", "Altura (cm)", media, bajo, alto)
    fig.update_layout(height=320)
    st.plotly_chart(fig, width="stretch")
    st.caption("Franja amarilla = su rango habitual (media ± 1 desvío) en el período.")

# ------------------------------------------------------------------ tablas de las fuentes
def tabla_gps(jugador: str) -> pd.DataFrame:
    filas = []
    for etiqueta, temps in {"2025": [2025], "2026": [2026], "2025 + 2026": [2025, 2026]}.items():
        r = dc.resumen_gps(jugador, temps)
        filas.append({"Temporada": etiqueta, "Partidos jugados": r["partidos"],
                      "Partidos del equipo": r["partidos_equipo"], "Titular": r["titular"],
                      "Minutos": round(r["minutos"]), "Min. por partido": round(r["minutos_por_partido"], 1),
                      "% de minutos": round(r["pct_minutos"], 1)})
    return pd.DataFrame(filas)


def tabla_cmj(cmj: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for m, (nombre, unidad, dec, _) in dc.METRICAS_CMJ.items():
        r = dc.resumen_cmj(cmj, m)
        filas.append({"Métrica": f"{nombre} ({unidad})", "Último": round(r["ultimo"], dec),
                      "Promedio del período": round(r["promedio"], dec),
                      "Dif. vs promedio (%)": round(r["dif_pct"], 1) if "asim" not in m else None,
                      "Máximo / mejor": round(r["maximo"], dec) if "asim" not in m else None})
    return pd.DataFrame(filas)


t_gps = tabla_gps(jugador)
t_cmj = tabla_cmj(cmj) if cmj_res else pd.DataFrame()
with st.expander("📋 Ver detalle: minutos por temporada y todas las métricas del CMJ"):
    st.markdown("**Participación en partidos oficiales, por temporada**")
    st.dataframe(t_gps, hide_index=True, width="stretch")
    if cmj_res:
        st.markdown(f"**Todas las métricas del CMJ ({periodo})**")
        st.dataframe(t_cmj, hide_index=True, width="stretch")
        st.caption("Valor de cada test = promedio de sus saltos. En tiempo de contracción el 'mejor' es el más "
                   "corto. Asimetrías en % (el signo indica el lado, convención de VALD).")


@st.cache_data(show_spinner=False)
def armar_pdf(jugador, gps, cmj_res, t_gps, t_cmj, partidos, cmj, filtros) -> bytes:
    bloques = [("kpis", {"Partidos jugados": gps["partidos"], "Minutos": num(gps["minutos"]),
                         "Min. por partido": num(gps["minutos_por_partido"]),
                         "% de minutos": f"{num(gps['pct_minutos'], 1)}%"})]
    if not partidos.empty:
        bloques.append(("imagen", g.png_minutos_por_partido(partidos), "Minutos en cada partido"))
    bloques.append(("tabla", t_gps, "Participación en partidos oficiales, por temporada"))
    if cmj_res:
        media, bajo, alto = dc.banda_habitual(cmj, "altura_cm")
        bloques += [("kpis", {"Último CMJ": f"{num(cmj_res['ultimo'], 1)} cm",
                              "vs su promedio": f"{num(cmj_res['dif_pct'], 1)}%",
                              "Promedio": f"{num(cmj_res['promedio'], 1)} cm (P{num(cmj_res.get('promedio_pct'))})",
                              "Máximo": f"{num(cmj_res['maximo'], 1)} cm (P{num(cmj_res.get('maximo_pct'))})"}),
                    ("imagen", g.png_evolucion_cmj(cmj, "altura_cm", "Altura de salto (cm)", media, bajo, alto),
                     "Evolución de la altura de salto (CMJ)"),
                    ("tabla", t_cmj, "Todas las métricas del CMJ")]
    return generar_pdf(f"Resumen · {jugador}", "Partidos (GPS STATSports) + saltabilidad (VALD ForceDecks)",
                       filtros, bloques)


st.divider()
barra_exportar(armar_pdf(jugador, gps, cmj_res, t_gps, t_cmj, partidos, cmj,
                         {"Jugador": jugador, "Temporada": periodo}),
               f"resumen_{jugador}_{periodo.replace(' + ', '_')}.pdf")
