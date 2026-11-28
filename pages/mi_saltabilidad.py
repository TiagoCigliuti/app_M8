"""
pages/mi_saltabilidad.py — Saltabilidad (CMJ) del jugador.

Tarjetas iguales a las del Inicio (para la métrica elegida): último test vs su promedio,
promedio y máximo con su percentil en el plantel, y tests con su rango habitual.
Gráficos: evolución con su rango habitual, dónde está en el plantel y radar vs su posición.

Datos: API de VALD (tests CMJ del jugador y del plantel; valor del test = promedio de sus saltos)
+ base SQLite (posición habitual en partidos, y minutos jugados antes de cada test en la tabla).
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

configurar_pagina("Saltabilidad", "🦘")
LoginController.requerir_login()
jugador = jugador_o_detener(LoginController.jugador_actual())
encabezado(f"Saltabilidad (CMJ) · {jugador}", "Tus tests de salto: evolución, tu lugar en el plantel y frente a tu posición")

# ------------------------------------------------------------------ filtros
f1, f2 = st.columns([1.4, 2])
temporadas = selector_temporada("ms_temp", f1)
metrica = f2.selectbox("Métrica", list(dc.METRICAS_CMJ), format_func=dc.nombre_metrica, key="ms_metrica")
periodo = " + ".join(map(str, temporadas))
nombre_periodo = "histórico" if len(temporadas) > 1 else periodo

cmj = dc.filtrar_cmj(cargar_cmj(jugador), temporadas)
if cmj.empty:
    st.info(f"No hay tests CMJ en {periodo}.")
    st.stop()
cmj = dc.carga_previa_a_tests(cmj, jugador)               # columnas de GPS para la tabla de tests
cmj_equipo = cargar_cmj_equipo_periodo(temporadas)

nombre_m, unidad, dec, mas_alto_mejor = dc.METRICAS_CMJ[metrica]
es_asimetria = mas_alto_mejor is None
r = dc.resumen_cmj(cmj, metrica)
media, bajo, alto = dc.banda_habitual(cmj, metrica)
pct = dc.percentiles_cmj(cmj_equipo, jugador, metrica) if not es_asimetria else {}
ayuda_pct = (f"Percentil = % del plantel por debajo (en tiempo de contracción, por encima: menos es mejor). "
             f"Jugadores con ≥ {dc.MIN_TESTS_PLANTEL} tests en el período: {pct.get('jugadores', 0)}.")


def con_unidad(v) -> str:
    return f"{num(v, dec)} {unidad}"


# ------------------------------------------------------------------ tarjetas (iguales al Inicio)
st.markdown(f"##### {nombre_m} ({unidad})")
k1, k2, k3, k4 = st.columns(4)
k1.metric(f"Último CMJ ({pd.to_datetime(r['fecha_ultimo']):%d/%m/%Y})", con_unidad(r["ultimo"]),
          delta=(f"{num(r['dif_pct'], 1)}% vs su promedio" if not es_asimetria
                 else "El signo indica el lado"),
          delta_color=("off" if es_asimetria else "inverse" if mas_alto_mejor is False else "normal"),
          delta_arrow="off" if es_asimetria else "auto",
          help="Promedio de los saltos del último test del período.")
k2.metric(f"Promedio {nombre_periodo}", con_unidad(r["promedio"]),
          delta=(f"Percentil {num(pct.get('promedio_pct'))} del plantel" if not es_asimetria else "Sin percentil"),
          delta_color="off", delta_arrow="off",
          help=f"Promedio de tus {r['tests']} tests del período. {ayuda_pct}")
k3.metric("Mejor registro" if mas_alto_mejor is False else "Máximo registrado",
          con_unidad(r["maximo"]) if not es_asimetria else "–",
          delta=(f"Percentil {num(pct.get('maximo_pct'))} del plantel" if not es_asimetria else "No aplica"),
          delta_color="off", delta_arrow="off",
          help="Altura: tu mejor salto. Tiempo de contracción: el más corto. " + ayuda_pct)
k4.metric("Tests", r["tests"], delta=f"Rango habitual: {num(bajo, dec)} – {num(alto, dec)} {unidad}",
          delta_color="off", delta_arrow="off",
          help="Rango habitual = media ± 1 desvío de tus tests (la franja amarilla del gráfico).")

# ------------------------------------------------------------------ evolución
st.markdown(f"**Evolución · {nombre_m}**")
st.plotly_chart(g.evolucion_cmj(cmj, metrica, dc.nombre_metrica(metrica), media, bajo, alto), width="stretch")
st.caption("Cada punto es un test (promedio de sus saltos). Franja amarilla = tu rango habitual. "
           "Si un test cae fuera de la franja, conviene mirar el contexto (carga, viaje, molestias).")

# ------------------------------------------------------------------ dónde estás en el plantel
plantel = dc.promedios_cmj_plantel(cmj_equipo, metrica)
st.markdown(f"**Dónde estás en el plantel · {nombre_m} ({nombre_periodo})**")
if es_asimetria:
    st.info("Para las asimetrías no se compara con el plantel: el signo indica el lado, no si es mejor o peor.")
elif plantel.empty or jugador not in set(plantel["codigo"]):
    st.info(f"Necesitás al menos {dc.MIN_TESTS_PLANTEL} tests en el período para compararte con el plantel.")
else:
    st.plotly_chart(g.posicion_en_plantel(plantel, jugador, dc.nombre_metrica(metrica), dec), width="stretch")
    st.caption(f"Cada punto gris es el promedio de otro jugador del plantel (sin identificarlo); la estrella sos vos. "
               f"Solo jugadores con ≥ {dc.MIN_TESTS_PLANTEL} tests en el período.")

# ------------------------------------------------------------------ radar vs posición
radar, linea = dc.radar_cmj_vs_posicion(cmj_equipo, jugador, temporadas)
nombre_pos = dc.POSICIONES.get(linea, "tu posición")
_, centro, _ = st.columns([1, 2, 1])
with centro:
    st.markdown(f"**Tu perfil de salto vs {nombre_pos.lower()}s · diferencia %**")
    if radar.empty:
        st.info("Sin datos suficientes de tu posición en el período para comparar.")
    else:
        st.plotly_chart(g.radar(radar, jugador, nombre_pos.lower() + "s"), width="stretch")
        st.caption("Cada eje = diferencia % entre tu promedio y el de los otros jugadores de tu posición "
                   "(posición habitual en partidos). Línea gris = 0%. En tiempo de contracción el signo está "
                   "invertido: hacia afuera siempre es mejor.")


# ------------------------------------------------------------------ tabla
def tabla_tests(d: pd.DataFrame) -> pd.DataFrame:
    """Una fila por test: métricas del CMJ (VALD) + carga de partidos previa (GPS)."""
    cols = ["fecha", "saltos", "peso_kg", "altura_cm", "altura_max_cm", "rsi_mod", "potencia_wkg",
            "tiempo_contraccion_ms", "asim_impulso_pct", "asim_aterrizaje_pct",
            "min_7d_previos", "dias_desde_partido"]
    t = d.sort_values("fecha_hora", ascending=False)[cols].round(
        {"peso_kg": 1, "altura_cm": 1, "altura_max_cm": 1, "rsi_mod": 2, "potencia_wkg": 1,
         "tiempo_contraccion_ms": 0, "asim_impulso_pct": 1, "asim_aterrizaje_pct": 1})
    return t.rename(columns={"fecha": "Fecha", "saltos": "Saltos", "peso_kg": "Peso (kg)",
                             "altura_cm": "Altura prom. (cm)", "altura_max_cm": "Mejor salto (cm)",
                             "rsi_mod": "RSI-mod", "potencia_wkg": "Potencia (W/kg)",
                             "tiempo_contraccion_ms": "T. contracción (ms)",
                             "asim_impulso_pct": "Asim. impulso (%)", "asim_aterrizaje_pct": "Asim. aterrizaje (%)",
                             "min_7d_previos": f"Min. en partidos ({dc.DIAS_PREVIOS} d previos)",
                             "dias_desde_partido": "Días desde el último partido"})


with st.expander("📋 Ver todos mis tests"):
    st.dataframe(tabla_tests(cmj), hide_index=True, width="stretch")
    st.caption("Cada fila es un test: sus métricas y, como contexto, los minutos que jugaste en partidos la semana "
               "anterior. Asimetrías: % de diferencia entre piernas; el signo indica el lado (convención de VALD).")


@st.cache_data(show_spinner=False)
def armar_pdf(cmj, plantel, radar, metrica, jugador, nombre_pos, pct, filtros) -> bytes:
    nombre, uni, d, mejor = dc.METRICAS_CMJ[metrica]
    et = dc.nombre_metrica(metrica)
    m, b, a = dc.banda_habitual(cmj, metrica)
    res = dc.resumen_cmj(cmj, metrica)
    asim = mejor is None
    bloques = [("kpis", {"Último": f"{num(res['ultimo'], d)} {uni}",
                         "Promedio": f"{num(res['promedio'], d)}" + ("" if asim else f" (P{num(pct.get('promedio_pct'))})"),
                         "Máximo": "–" if asim else f"{num(res['maximo'], d)} (P{num(pct.get('maximo_pct'))})",
                         "Tests": f"{res['tests']} · rango {num(b, d)}–{num(a, d)}"}),
               ("imagen", g.png_evolucion_cmj(cmj, metrica, et, m, b, a), f"Evolución · {et}")]
    if not asim and not plantel.empty and jugador in set(plantel["codigo"]):
        bloques.append(("imagen", g.png_posicion_en_plantel(plantel, jugador, et), f"Dónde está en el plantel · {nombre}"))
    if not radar.empty:
        bloques.append(("imagen", g.png_radar(radar, jugador, nombre_pos.lower() + "s"),
                        f"Perfil de salto vs {nombre_pos.lower()}s (diferencia %)", 95))
    bloques.append(("tabla", tabla_tests(cmj), "Todos sus tests"))
    return generar_pdf(f"Saltabilidad (CMJ) · {jugador}", "VALD ForceDecks (API) + GPS STATSports (SQLite)",
                       filtros, bloques)


st.divider()
barra_exportar(armar_pdf(cmj, plantel, radar, metrica, jugador, nombre_pos, pct,
                         {"Jugador": jugador, "Temporada": periodo, "Métrica": nombre_m}),
               f"saltabilidad_{jugador}_{periodo.replace(' + ', '_')}.pdf")
