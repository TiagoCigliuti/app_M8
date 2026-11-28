"""
pages/mis_partidos.py — Perfil físico del jugador en partidos (VALORES REALES, sin normalizar a 90').

Fila 1 (no depende de la métrica): partidos oficiales (y cuántos completos), posición habitual
(y secundaria) y velocidad máxima con su percentil en el plantel.
Fila 2 (métrica elegida): promedio en partidos completos y máximo, con sus percentiles, y la
diferencia con el promedio de su posición.
Después: evolución, top 3 partidos, radar de diferencias con su posición.

Fuentes: base SQLite (GPS de partidos) + API de VALD (CMJ con el que llegó a cada partido, en
el listado completo de partidos).
"""
import pandas as pd
import streamlit as st

from common import graficos as g
from common.componentes import cargar_cmj, jugador_o_detener, selector_temporada
from common.estilos import configurar_pagina, encabezado, num
from common.exportar import barra_exportar
from common.pdf_generator import generar_pdf
from controllers import datos_controller as dc
from controllers.login_controller import LoginController

configurar_pagina("Partidos", "📅")
LoginController.requerir_login()
jugador = jugador_o_detener(LoginController.jugador_actual())
encabezado(f"Partidos · {jugador}", "Tu perfil físico en partidos y cómo te comparás con tu posición y el plantel")

# ------------------------------------------------------------------ filtros
f1, f2, f3 = st.columns([1.4, 1.8, 1.2])
temporadas = selector_temporada("mp_temp", f1)
metrica = f2.selectbox("Métrica", list(dc.METRICAS), format_func=dc.nombre_metrica, key="mp_metrica")
solo_comp = f3.toggle("Solo comparables", value=True, key="mp_comp",
                      help="Excluye partidos con alargue (más de 120') o cortos: no son comparables con uno normal")
periodo = " + ".join(map(str, temporadas))

registros = dc.registros_con_partido()
registros = registros[registros["temporada"].isin(temporadas) & (registros["oficial"] == 1)]
if solo_comp:
    registros = registros[registros["comparable"] == 1]
propio = registros[registros["jugador"] == jugador].sort_values("fecha").reset_index(drop=True)
if propio.empty:
    st.warning("No tenés partidos con estos filtros.")
    st.stop()

fija = dc.ficha_fija(jugador, temporadas)
ficha = dc.ficha_metrica(registros, jugador, metrica)
nombre_m, unidad, dec = dc.METRICAS[metrica]
cmj = cargar_cmj(jugador)                                 # fuente 2: CMJ con el que llegó a cada partido
propio = dc.partidos_con_cmj_previo(propio, cmj)

# ------------------------------------------------------------------ fila 1 (fija)
st.markdown("##### Tu temporada")
k1, k2, k3 = st.columns(3)
k1.metric("Partidos jugados", fija["partidos"],
          delta=f"{fija['completos']} completos (≥ {dc.MINUTOS_COMPLETO}')", delta_color="off", delta_arrow="off",
          help="Partidos oficiales del período (igual que en el Inicio). Completos = jugaste 90' o más.")
k2.metric("Posición habitual", fija["posicion"],
          delta=(f"Secundaria: {fija['secundaria']} ({fija['partidos_secundaria']} partidos)"
                 if fija["secundaria"] else "Sin posición secundaria"), delta_color="off", delta_arrow="off",
          help="Habitual = la posición en la que más partidos jugaste. Secundaria = la siguiente, si jugaste ahí "
               "al menos 2 partidos.")
k3.metric("Velocidad máxima", f"{num(fija['vel_max'], 1)} km/h",
          delta=f"Percentil {num(fija['vel_percentil'])} del plantel", delta_color="off", delta_arrow="off",
          help=f"Tu pico en partidos oficiales: {fija['vel_partido']}. Se descartan picos > {dc.VEL_MAX_VALIDA} km/h "
               "(errores del GPS). Percentil = % del plantel con velocidad máxima menor.")

# ------------------------------------------------------------------ fila 2 (métrica)
st.markdown(f"##### {nombre_m} ({unidad})")
if ficha:
    k1, k2, k3 = st.columns(3)
    k1.metric("Promedio", num(ficha["promedio"], dec),
              delta=f"Percentil {num(ficha['promedio_pct'])} del plantel", delta_color="off", delta_arrow="off",
              help=f"Promedio de tus {ficha['partidos_validos']} partidos completos (≥ {dc.MINUTOS_COMPLETO}'), "
                   "con valores reales: se compara partido entero contra partido entero.")
    k2.metric("Máximo", num(ficha["maximo"], dec),
              delta=f"Percentil {num(ficha['maximo_pct'])} del plantel", delta_color="off", delta_arrow="off",
              help="Tu mejor partido (valor real, de cualquier duración).")
    vs = ficha["vs_posicion"]
    k3.metric(f"vs promedio de {fija['posicion'].lower()}s", f"{'+' if vs >= 0 else ''}{num(vs, 1)}%",
              delta=f"Promedio de la posición: {num(ficha['prom_posicion'], dec)}", delta_color="off", delta_arrow="off",
              help="Diferencia entre tu promedio y el de los otros jugadores de tu posición (partidos completos).")
    if ficha["partidos_validos"] == 0:
        st.info(f"No tenés partidos completos (≥ {dc.MINUTOS_COMPLETO}') en el período: el promedio y la "
                "comparación con tu posición necesitan al menos uno.")
st.caption(f"Valores reales del partido (sin normalizar a 90'). Promedios y percentiles con partidos completos "
           f"(≥ {dc.MINUTOS_COMPLETO}'); percentil 80 = superás al 80% del plantel "
           f"(jugadores con ≥ {dc.MIN_PARTIDOS_PLANTEL} partidos completos).")

# ------------------------------------------------------------------ evolución (todo el ancho)
st.markdown(f"**Evolución partido a partido · {nombre_m}**")
st.plotly_chart(g.evolucion_jugador(propio, metrica, dc.nombre_metrica(metrica)), width="stretch")
st.caption(f"Valor real de cada partido. Amarillo = completo (≥ {dc.MINUTOS_COMPLETO}'), gris = parcial. "
           "Línea negra = media móvil de los últimos 5 partidos (completos y parciales).")


# ------------------------------------------------------------------ top 3 (todo el ancho)
def tabla_top(d: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "": ["🥇", "🥈", "🥉"][:len(d)], "Fecha": d["fecha"], "Rival": d["rival"], "Torneo": d["torneo"],
        "Condición": d["condicion"], "Minutos": d["minutos"].round(0),
        f"{nombre_m} ({unidad})": d[metrica].round(dec)})


def tabla_partidos(d: pd.DataFrame) -> pd.DataFrame:
    t = d[["fecha", "rival", "torneo", "condicion", "linea", "minutos", *dc.METRICAS, "cmj_altura_cm"]].copy()
    t["minutos"] = t["minutos"].round(0)
    t["cmj_altura_cm"] = t["cmj_altura_cm"].round(1)
    for m in dc.METRICAS:
        t[m] = t[m].round(dc.decimales(m))
    return t.sort_values("fecha", ascending=False).rename(columns={
        "fecha": "Fecha", "rival": "Rival", "torneo": "Torneo", "condicion": "Condición", "linea": "Posición",
        "minutos": "Minutos", "cmj_altura_cm": "CMJ previo (cm)",
        **{m: dc.nombre_metrica(m) for m in dc.METRICAS}})


top = dc.top_partidos(propio, jugador, metrica)
st.markdown(f"**🏆 Tus 3 mejores partidos · {nombre_m}**")
st.dataframe(tabla_top(top), hide_index=True, width="stretch")
st.caption("Valores reales: mirá los minutos de cada partido.")

# ------------------------------------------------------------------ radar (centrado; la otra mitad queda pendiente)
radar = dc.radar_vs_posicion(registros, jugador)
_, centro, _ = st.columns([1, 2, 1])
with centro:
    st.markdown(f"**Tu perfil vs {fija['posicion'].lower()}s · diferencia %**")
    if radar.empty or radar["diferencia"].isna().all():
        st.info("Sin partidos completos suficientes (tuyos o de tu posición) para comparar en el período.")
    else:
        st.plotly_chart(g.radar(radar.dropna(subset=["diferencia"]), jugador, fija["posicion"].lower() + "s"),
                        width="stretch")
        st.caption("Cada eje = diferencia % entre tu promedio y el de tu posición (partidos completos). "
                   "Línea gris = 0% (igual a tu posición): hacia afuera, por encima; hacia adentro, por debajo.")

with st.expander("📋 Ver todos mis partidos"):
    st.dataframe(tabla_partidos(propio), hide_index=True, width="stretch")
    st.caption(f"Valores reales de cada partido. CMJ previo: tu último test de salto antes del partido "
               f"(hasta {dc.DIAS_CMJ_VIGENTE} días).")


@st.cache_data(show_spinner=False)
def armar_pdf(jugador, fija, ficha, radar, propio, top, metrica, filtros) -> bytes:
    nombre, uni, d = dc.METRICAS[metrica]
    bloques = [("kpis", {"Partidos jugados": f"{fija['partidos']} ({fija['completos']} completos)",
                         "Posición": fija["posicion"] + (f" / {fija['secundaria']}" if fija["secundaria"] else ""),
                         "Velocidad máxima": f"{num(fija['vel_max'], 1)} km/h (P{num(fija['vel_percentil'])})"})]
    if ficha:
        bloques.append(("kpis", {f"Promedio {nombre}": f"{num(ficha['promedio'], d)} (P{num(ficha['promedio_pct'])})",
                                 "Máximo": f"{num(ficha['maximo'], d)} (P{num(ficha['maximo_pct'])})",
                                 "vs su posición": f"{num(ficha['vs_posicion'], 1)}%"}))
    bloques += [
        ("imagen", g.png_evolucion_jugador(propio, metrica, dc.nombre_metrica(metrica)), f"Evolución por partido · {nombre}"),
        ("tabla", tabla_top(top).drop(columns=[""]), f"Sus 3 mejores partidos · {nombre} ({uni})"),
    ]
    if not radar.empty and radar["diferencia"].notna().any():
        bloques.append(("imagen", g.png_radar(radar.dropna(subset=["diferencia"]), jugador,
                                              fija["posicion"].lower() + "s"),
                        "Perfil vs su posición (diferencia %)", 95))
    bloques.append(("tabla", tabla_partidos(propio), "Todos sus partidos (valores reales) y CMJ previo"))
    return generar_pdf(f"Partidos · {jugador}", "GPS STATSports (base SQLite) + CMJ VALD (API)", filtros, bloques)


st.divider()
barra_exportar(armar_pdf(jugador, fija, ficha, radar, propio, top, metrica,
                         {"Jugador": jugador, "Temporada": periodo, "Métrica": nombre_m,
                          "Solo comparables": "sí" if solo_comp else "no"}),
               f"partidos_{jugador}_{periodo.replace(' + ', '_')}.pdf")
