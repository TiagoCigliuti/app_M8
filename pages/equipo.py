"""
pages/equipo.py — Datos COLECTIVOS del equipo (la ven todos los usuarios).

Sección Partidos (base SQLite, GPS): total del equipo por partido (valores reales), mediana por
línea y por torneo, top 5 de partidos.
Sección Saltabilidad (API de VALD, CMJ): jugadores evaluados, promedio del plantel, última
evaluación vs la anterior, CMJ por evaluación y por posición.
Privacidad: no se muestran datos individuales de otros jugadores. El CMJ por día solo aparece si
ese día se evaluaron al menos 5 jugadores (con 1-2, "el promedio del plantel" sería el dato de una
persona).
"""
import pandas as pd
import streamlit as st

from common import graficos as g
from common.componentes import cargar_cmj_equipo_periodo, selector_temporada
from common.estilos import configurar_pagina, encabezado, num
from common.exportar import barra_exportar
from common.pdf_generator import generar_pdf
from controllers import datos_controller as dc
from controllers.login_controller import LoginController

configurar_pagina("Equipo", "👥")
LoginController.requerir_login()
encabezado("Equipo", "Datos colectivos: demanda del equipo en partidos y saltabilidad del plantel")

# ------------------------------------------------------------------ filtros
f1, f2, f3 = st.columns([1.4, 1.8, 1.8])
temporadas = selector_temporada("eq_temp", f1)
metrica = f2.selectbox("Métrica de partido", list(dc.METRICAS), format_func=dc.nombre_metrica, key="eq_metrica")
metrica_cmj = f3.selectbox("Métrica de CMJ", list(dc.METRICAS_RADAR_CMJ), format_func=dc.nombre_metrica,
                           key="eq_metrica_cmj")
periodo = " + ".join(map(str, temporadas))
nombre_m, unidad, dec = dc.METRICAS[metrica]
nombre_c, unidad_c, dec_c, mejor_c = dc.METRICAS_CMJ[metrica_cmj]

# ================================================================== PARTIDOS
partidos = dc.partidos_equipo(temporadas)
comparables = partidos[partidos["tipo"] == "Comparable"]
sin_alargue = partidos[(partidos["oficial"] == 1) & (partidos["tipo"] != "Alargue")]
registros = dc.registros_con_partido()
registros = registros[registros["temporada"].isin(temporadas) & (registros["comparable"] == 1)]
lineas = dc.demanda_por_linea(registros)
torneos = dc.demanda_por_torneo(partidos)

st.subheader("⚽ Partidos")
st.markdown(f"##### Total del equipo · {nombre_m} ({unidad})")
k1, k2, k3 = st.columns(3)
k1.metric("Partidos", len(partidos), delta=f"{len(comparables)} comparables", delta_color="off", delta_arrow="off",
          help="Todos los partidos del período (oficiales, amistosos y juveniles). Comparables = oficiales de "
               "duración normal (sin alargue ni partido corto).")
k2.metric("Promedio por partido", num(comparables[metrica].mean(), dec),
          delta=f"Mediana: {num(comparables[metrica].median(), dec)}", delta_color="off", delta_arrow="off",
          help="Promedio del total del equipo (suma de todos los jugadores) en los partidos comparables.")
if not sin_alargue.empty:
    fila_max = sin_alargue.loc[sin_alargue[metrica].idxmax()]
    k3.metric("Máximo registrado", num(fila_max[metrica], dec),
              delta=f"{fila_max['rival']} ({pd.to_datetime(fila_max['fecha']):%d/%m/%Y})", delta_color="off",
              delta_arrow="off", help="Mayor total del equipo en un partido oficial sin alargue.")

st.markdown(f"**Total del equipo en cada partido · {nombre_m}**")
st.plotly_chart(g.evolucion_equipo(partidos, metrica, dc.nombre_metrica(metrica)), width="stretch")
st.caption("Total del equipo = suma de la métrica de todos los jugadores (valores reales). Amarillo = comparable; "
           "gris = no comparable (alargue, partido corto, amistoso o juveniles: el motivo aparece al pasar el mouse). "
           "La media móvil usa solo los comparables.")

c1, c2 = st.columns(2)
with c1:
    st.markdown("**Mediana por línea** · jugador en partido completo")
    st.plotly_chart(g.barras_lineas(lineas, metrica, dc.nombre_metrica(metrica)), width="stretch")
    st.caption(f"Valor de un jugador en un partido completo (≥ {dc.MINUTOS_COMPLETO}'), mediana de cada línea.")
with c2:
    st.markdown("**Mediana por torneo** · total del equipo por partido")
    if not torneos.empty:
        st.plotly_chart(g.barras_simples(torneos, "grupo_torneo", metrica, dc.nombre_metrica(metrica), "partidos", dec),
                        width="stretch")
    st.caption("Mediana del total del equipo en los partidos comparables de cada tipo de torneo (n = partidos).")


def tabla_top(d: pd.DataFrame) -> pd.DataFrame:
    t = d.nlargest(5, metrica).reset_index(drop=True)
    return pd.DataFrame({
        "": ["🥇", "🥈", "🥉", "4.º", "5.º"][:len(t)], "Fecha": t["fecha"], "Rival": t["rival"],
        "Torneo": t["torneo"], "Duración": t["minutos_max"].round(0),
        "Tipo": t["tipo"].replace({"Comparable": "Normal"}), "Resultado": t["resultado"],
        f"{nombre_m} ({unidad})": t[metrica].round(dec)})


st.markdown(f"**🏆 Top 5 partidos del equipo · {nombre_m}**")
st.dataframe(tabla_top(partidos), hide_index=True, width="stretch")
st.caption("Todos los partidos del período. Duración = minutos del jugador que más jugó; 'Alargue' = fue a "
           "tiempo extra (más minutos, por eso totales más altos).")

# ================================================================== SALTABILIDAD
st.subheader("🦘 Saltabilidad (CMJ)")
cmj = cargar_cmj_equipo_periodo(temporadas)
evaluaciones = dc.evaluaciones_plantel(cmj)
por_posicion = dc.cmj_por_posicion(cmj, temporadas, metrica_cmj)
if cmj.empty:
    st.info(f"No hay tests CMJ del plantel en {periodo}.")
else:
    prom_jug = cmj.groupby("codigo")[metrica_cmj].mean()
    ult = dc.ultima_evaluacion(evaluaciones, metrica_cmj)
    st.markdown(f"##### {nombre_c} ({unidad_c})")
    k1, k2, k3 = st.columns(3)
    k1.metric("Jugadores evaluados", int(cmj["codigo"].nunique()), delta=f"{len(cmj)} tests en el período",
              delta_color="off", delta_arrow="off")
    k2.metric("Promedio del plantel", f"{num(prom_jug.mean(), dec_c)} {unidad_c}",
              delta=f"Mediana: {num(prom_jug.median(), dec_c)} {unidad_c}", delta_color="off", delta_arrow="off",
              help="Promedio de los promedios de cada jugador (cada jugador pesa lo mismo).")
    if ult:
        k3.metric(f"Última evaluación ({pd.to_datetime(ult['fecha']):%d/%m/%Y})", f"{num(ult['valor'], dec_c)} {unidad_c}",
                  delta=f"{num(ult['dif_pct'], 1)}% vs la anterior",
                  delta_color="inverse" if mejor_c is False else "normal",
                  help=f"Promedio de los {ult['jugadores']} jugadores evaluados ese día, comparado con la evaluación "
                       f"anterior. Evaluación = día con ≥ {dc.MIN_JUGADORES_EVALUACION} jugadores.")

    st.markdown(f"**CMJ del plantel en cada evaluación · {nombre_c}**")
    if not evaluaciones.empty:
        st.plotly_chart(g.cmj_por_evaluacion(evaluaciones, metrica_cmj, dc.nombre_metrica(metrica_cmj)), width="stretch")
    st.caption(f"Promedio de los jugadores evaluados cada día (solo días con ≥ {dc.MIN_JUGADORES_EVALUACION} "
               "jugadores, para no mostrar datos individuales). Tamaño del punto = jugadores evaluados.")

    _, centro, _ = st.columns([1, 2, 1])
    with centro:
        st.markdown(f"**Comparación por posición · {nombre_c}**")
        if not por_posicion.empty:
            st.plotly_chart(g.barras_simples(por_posicion, "posicion", "valor", dc.nombre_metrica(metrica_cmj),
                                             "jugadores", dec_c), width="stretch")
        st.caption("Promedio de los jugadores de cada posición (posición habitual en partidos; n = jugadores).")


# ------------------------------------------------------------------ detalle
def tabla_partidos(d: pd.DataFrame) -> pd.DataFrame:
    t = d[["fecha", "rival", "torneo", "tipo", "condicion", "resultado", "jugadores", *dc.METRICAS]].copy()
    for m in dc.METRICAS:
        t[m] = t[m].round(dc.decimales(m))
    return t.sort_values("fecha", ascending=False).rename(columns={
        "fecha": "Fecha", "rival": "Rival", "torneo": "Torneo", "tipo": "Tipo", "condicion": "Localía",
        "resultado": "Resultado", "jugadores": "Jugadores", **{m: dc.nombre_metrica(m) for m in dc.METRICAS}})


def tabla_lineas(t: pd.DataFrame) -> pd.DataFrame:
    d = t.copy()
    d["linea"] = d["linea"].astype(str)
    for m in dc.METRICAS:
        d[m] = d[m].round(dc.decimales(m))
    return d.rename(columns={"temporada": "Temporada", "linea": "Línea", **{m: dc.nombre_metrica(m) for m in dc.METRICAS}})


def tabla_torneos(t: pd.DataFrame) -> pd.DataFrame:
    d = t.copy()
    for m in dc.METRICAS:
        d[m] = d[m].round(dc.decimales(m))
    return d.rename(columns={"grupo_torneo": "Torneo", "partidos": "Partidos", **{m: dc.nombre_metrica(m) for m in dc.METRICAS}})


def tabla_evaluaciones(d: pd.DataFrame) -> pd.DataFrame:
    if d.empty:
        return d
    return d.sort_values("fecha", ascending=False).round(
        {"altura_cm": 1, "rsi_mod": 2, "potencia_wkg": 1, "potencia_exc_wkg": 1, "tiempo_contraccion_ms": 0}).rename(
        columns={"fecha": "Fecha", "jugadores": "Jugadores evaluados", "altura_cm": "Altura prom. (cm)",
                 "rsi_mod": "RSI-mod", "potencia_wkg": "Potencia (W/kg)", "potencia_exc_wkg": "Pot. excéntrica (W/kg)",
                 "tiempo_contraccion_ms": "T. contracción (ms)"})


with st.expander("📋 Ver detalle: partidos, líneas, torneos y evaluaciones de CMJ"):
    st.markdown("**Total del equipo en cada partido**")
    st.dataframe(tabla_partidos(partidos), hide_index=True, width="stretch")
    st.markdown("**Mediana por línea (jugador en partido completo)**")
    st.dataframe(tabla_lineas(lineas), hide_index=True, width="stretch")
    st.markdown("**Mediana por torneo (total del equipo, partidos comparables)**")
    st.dataframe(tabla_torneos(torneos), hide_index=True, width="stretch")
    st.markdown("**CMJ promedio del plantel en cada evaluación**")
    st.dataframe(tabla_evaluaciones(evaluaciones), hide_index=True, width="stretch")


@st.cache_data(show_spinner=False)
def armar_pdf(partidos, lineas, torneos, evaluaciones, por_posicion, metrica, metrica_cmj, filtros) -> bytes:
    nombre, uni, d = dc.METRICAS[metrica]
    comp = partidos[partidos["tipo"] == "Comparable"]
    bloques = [
        ("kpis", {"Partidos": f"{len(partidos)} ({len(comp)} comparables)",
                  f"Promedio {nombre}": num(comp[metrica].mean(), d),
                  "Máximo (sin alargue)": num(partidos[(partidos["oficial"] == 1) & (partidos["tipo"] != "Alargue")][metrica].max(), d)}),
        ("imagen", g.png_evolucion_equipo(partidos, metrica, dc.nombre_metrica(metrica)),
         f"Total del equipo en cada partido · {dc.nombre_metrica(metrica)}"),
        ("imagen", g.png_barras_lineas(lineas, metrica, dc.nombre_metrica(metrica)), "Mediana por línea (partidos completos)"),
    ]
    if not torneos.empty:
        bloques.append(("imagen", g.png_barras_simples(torneos, "grupo_torneo", metrica, dc.nombre_metrica(metrica),
                                                       "partidos", d), "Mediana por torneo (total del equipo)"))
    bloques.append(("tabla", tabla_top(partidos).drop(columns=[""]), f"Top 5 partidos · {nombre} ({uni})"))
    if not evaluaciones.empty:
        bloques.append(("imagen", g.png_cmj_por_evaluacion(evaluaciones, metrica_cmj, dc.nombre_metrica(metrica_cmj)),
                        f"CMJ del plantel por evaluación · {dc.nombre_metrica(metrica_cmj)}"))
    if not por_posicion.empty:
        bloques.append(("imagen", g.png_barras_simples(por_posicion, "posicion", "valor", dc.nombre_metrica(metrica_cmj),
                                                       "jugadores", dc.decimales(metrica_cmj)),
                        f"CMJ por posición · {dc.nombre_metrica(metrica_cmj)}"))
    bloques += [("tabla", tabla_partidos(partidos), "Total del equipo en cada partido"),
                ("tabla", tabla_evaluaciones(evaluaciones), "CMJ promedio del plantel en cada evaluación")]
    return generar_pdf("Equipo · datos colectivos", "GPS STATSports (SQLite) + CMJ VALD (API)", filtros, bloques)


st.divider()
barra_exportar(armar_pdf(partidos, lineas, torneos, evaluaciones, por_posicion, metrica, metrica_cmj,
                         {"Temporada": periodo, "Métrica de partido": nombre_m, "Métrica de CMJ": nombre_c}),
               f"equipo_{periodo.replace(' + ', '_')}.pdf")
