"""
controllers/datos_controller.py — Lógica de datos de la app.

Las páginas NO hablan directo con la base ni con la API: piden los datos acá.
Este controlador combina las dos fuentes:
    FUENTE 1  models/sqlite.py    -> GPS de partidos por jugador / equipo (base SQLite)
    FUENTE 2  models/vald_api.py  -> CMJ (saltabilidad) de cada jugador (API de VALD en vivo)

Criterios:
  - Se muestran VALORES REALES de cada partido (no se normaliza a 90': no se puede saber
    si un jugador que jugó 61' habría sostenido el ritmo 90' — decisión de Tiago).
  - Para comparar de forma justa (promedios, percentiles, radar, posición, líneas) se usan
    solo PARTIDOS COMPLETOS: minutos >= MINUTOS_COMPLETO (90'), como en el perfilado del M6.
  - Demanda del EQUIPO en un partido = SUMA de la métrica de todos los jugadores que jugaron.
  - % de minutos = minutos jugados / suma de la duración de los partidos OFICIALES del
    equipo en el período (duración = minutos del jugador que más jugó en cada partido).
  - CMJ: el valor de cada test = PROMEDIO de sus saltos; "máximo" = mejor salto registrado.
"""
import numpy as np
import pandas as pd

import models.sqlite as db
from models import vald_api

MINUTOS_COMPLETO = 90       # partido completo (criterio del perfilado del M6)
DIAS_PREVIOS = 7            # minutos jugados en los N días antes de cada CMJ
DIAS_CMJ_VIGENTE = 30       # un CMJ "acompaña" a los partidos de los 30 días siguientes

# clave -> (nombre para mostrar, unidad, decimales)
METRICAS = {
    "distancia": ("Distancia total", "m", 0),
    "hsr": ("HSR", "m", 0),
    "sprint_m": ("Sprint", "m", 0),
    "sprints_n": ("Sprints", "n.º", 1),
    "acc": ("Aceleraciones", "n.º", 0),
    "dec": ("Desaceleraciones", "n.º", 0),
}
METRICAS_CMJ = vald_api.NOMBRES_CMJ
LINEAS = ["ZAG", "LAT", "VOL", "EXT", "DEL"]


def nombre_metrica(clave: str, con_unidad: bool = True) -> str:
    nombre, unidad = (METRICAS[clave][:2] if clave in METRICAS else METRICAS_CMJ[clave][:2])
    return f"{nombre} ({unidad})" if con_unidad else nombre


def decimales(clave: str) -> int:
    return METRICAS[clave][2] if clave in METRICAS else METRICAS_CMJ[clave][2]


# =============================================================== FUENTE 1: GPS
SQL_EQUIPO = """
SELECT p.id_partido, p.fecha, p.temporada, p.torneo, p.grupo_torneo, p.oficial, p.rival,
       p.condicion, p.resultado, p.duracion, p.comparable, p.minutos_max,
       COUNT(*)              AS jugadores,
       SUM(r.distancia)      AS distancia,
       SUM(r.hsr)            AS hsr,
       SUM(r.sprint_m)       AS sprint_m,
       SUM(r.sprints_n)      AS sprints_n,
       SUM(r.acc)            AS acc,
       SUM(r.dec)            AS dec
FROM partidos p JOIN registros r USING (id_partido)
WHERE r.minutos > 0
GROUP BY p.id_partido
ORDER BY p.fecha
"""


def demanda_por_partido() -> pd.DataFrame:
    """Demanda TOTAL del equipo en cada partido (suma de todos los jugadores, valores reales)."""
    return db.consultar(SQL_EQUIPO)


def registros_con_partido() -> pd.DataFrame:
    """Registros jugador-partido con minutos (valores reales) y marca de partido completo."""
    r = db.consultar("""
        SELECT id_partido, jugador, condicion, linea, minutos, distancia, hsr, sprint_m,
               sprints_n, acc, dec, vel_max, fecha, temporada, torneo, grupo_torneo,
               oficial, rival, localia, resultado, duracion, comparable
        FROM v_registros WHERE minutos > 0
    """)
    r["completo"] = r["minutos"] >= MINUTOS_COMPLETO
    return r


def partidos_del_periodo(temporadas) -> pd.DataFrame:
    return db.consultar(
        f"SELECT * FROM partidos WHERE oficial = 1 AND temporada IN ({','.join('?' * len(temporadas))})",
        tuple(temporadas))


def resumen_gps(jugador: str, temporadas) -> dict:
    """Partidos jugados, minutos y % de minutos (sobre partidos oficiales del equipo)."""
    r = registros_con_partido()
    propio = r[(r["jugador"] == jugador) & r["temporada"].isin(temporadas) & (r["oficial"] == 1)]
    posibles = partidos_del_periodo(temporadas)
    minutos_posibles = posibles["minutos_max"].sum()
    return {
        "partidos": len(propio),
        "partidos_equipo": len(posibles),
        "titular": int((propio["condicion"] == "Titular").sum()),
        "minutos": propio["minutos"].sum(),
        "minutos_por_partido": propio["minutos"].mean() if len(propio) else np.nan,
        "minutos_posibles": minutos_posibles,
        "pct_minutos": propio["minutos"].sum() / minutos_posibles * 100 if minutos_posibles else np.nan,
        "linea": propio["linea"].mode().iloc[0] if propio["linea"].notna().any() else None,
    }


def partidos_jugador(jugador: str, temporadas) -> pd.DataFrame:
    """Partidos oficiales del jugador en el período (para el gráfico de minutos)."""
    r = registros_con_partido()
    return (r[(r["jugador"] == jugador) & r["temporada"].isin(temporadas) & (r["oficial"] == 1)]
            .sort_values("fecha").reset_index(drop=True))


def filtrar_cmj(cmj: pd.DataFrame, temporadas) -> pd.DataFrame:
    """Tests CMJ de las temporadas elegidas (el filtro de año aplica a las dos fuentes)."""
    if cmj.empty:
        return cmj
    return cmj[cmj["fecha"].str[:4].astype(int).isin(temporadas)].reset_index(drop=True)


def demanda_por_linea(registros: pd.DataFrame) -> pd.DataFrame:
    """Mediana de cada línea en PARTIDOS COMPLETOS (valores reales), por temporada."""
    t = (registros[registros["completo"]].dropna(subset=["linea"]).groupby(["temporada", "linea"])
         [list(METRICAS)].median().reset_index())
    t["linea"] = pd.Categorical(t["linea"], LINEAS, ordered=True)
    return t.sort_values(["temporada", "linea"])


# =============================================================== PÁGINA PARTIDOS
POSICIONES = {"ZAG": "Zaguero", "LAT": "Lateral", "VOL": "Volante", "EXT": "Extremo", "DEL": "Delantero"}
VEL_MAX_VALIDA = 36          # km/h: por encima es un pico erróneo del GPS (criterio del M6)
MIN_PARTIDOS_PLANTEL = 3     # para entrar en los percentiles, cada jugador necesita ≥ 3 partidos completos
NOMBRE_CORTO = {"distancia": "Distancia", "hsr": "HSR", "sprint_m": "Sprint (m)",
                "sprints_n": "Sprints (n.º)", "acc": "Aceleraciones", "dec": "Desaceleraciones"}


def _percentil(valor, valores: pd.Series) -> float:
    """% del plantel que está POR DEBAJO del valor (100 = el más alto)."""
    v = valores.dropna()
    return float((v < valor).mean() * 100) if len(v) and pd.notna(valor) else np.nan


def ficha_fija(jugador: str, temporadas) -> dict:
    """Datos que NO cambian con la métrica: partidos (oficiales), posición habitual y velocidad máxima."""
    r = registros_con_partido()
    r = r[r["temporada"].isin(temporadas) & (r["oficial"] == 1)].copy()
    r["vel_ok"] = r["vel_max"].where(r["vel_max"] <= VEL_MAX_VALIDA)
    por_jugador = r.groupby("jugador").agg(partidos=("id_partido", "count"), vel=("vel_ok", "max"))
    propio = r[r["jugador"] == jugador]
    vel = propio["vel_ok"].max()
    fila_vel = propio.loc[propio["vel_ok"].idxmax()] if propio["vel_ok"].notna().any() else None
    plantel = por_jugador.loc[por_jugador["partidos"] >= MIN_PARTIDOS_PLANTEL, "vel"]
    conteo = propio["linea"].value_counts()
    linea = conteo.index[0] if len(conteo) else None
    # Posición secundaria: la 2.ª más frecuente, si jugó al menos 2 partidos ahí
    secundaria = POSICIONES.get(conteo.index[1]) if len(conteo) > 1 and conteo.iloc[1] >= 2 else None
    return {"partidos": len(propio), "completos": int(propio["completo"].sum()),
            "linea": linea, "posicion": POSICIONES.get(linea, "s/d"), "secundaria": secundaria,
            "partidos_secundaria": int(conteo.iloc[1]) if secundaria else 0,
            "vel_max": vel, "vel_percentil": _percentil(vel, plantel),
            "vel_partido": f"{fila_vel['rival']} ({fila_vel['fecha']})" if fila_vel is not None else ""}


def ficha_metrica(registros: pd.DataFrame, jugador: str, metrica: str) -> dict:
    """
    Datos de la métrica elegida (VALORES REALES), sobre los registros ya filtrados:
      - promedio en partidos COMPLETOS + percentil en el plantel
      - máximo en CUALQUIER partido (valor real) + percentil en el plantel
      - % vs el promedio (partidos completos) de los OTROS jugadores de su posición
    """
    col = metrica
    validos = registros[registros["completo"]].dropna(subset=[col])
    por_jug = validos.groupby("jugador").agg(n=(col, "count"), promedio=(col, "mean"), linea=("linea", lambda s: s.mode().iloc[0] if s.notna().any() else None))
    # jugadores sin partidos completos (ej. suplentes habituales): sin promedio, pero con máximo y posición
    todos = registros.dropna(subset=[col]).groupby("jugador").agg(
        maximo=(col, "max"), linea_todos=("linea", lambda s: s.mode().iloc[0] if s.notna().any() else None))
    por_jug = por_jug.reindex(por_jug.index.union(todos.index))
    por_jug["maximo"] = todos["maximo"]
    por_jug["n"] = por_jug["n"].fillna(0)
    por_jug["linea"] = por_jug["linea"].fillna(todos["linea_todos"])
    plantel = por_jug[por_jug["n"] >= MIN_PARTIDOS_PLANTEL]
    if jugador not in por_jug.index:
        return {}
    propio = por_jug.loc[jugador]
    linea = propio["linea"]
    # Posición: alcanza con ≥ 1 partido completo por compañero (los delanteros casi nunca completan 90')
    companeros = por_jug[(por_jug["n"] >= 1) & (por_jug["linea"] == linea) & (por_jug.index != jugador)]
    misma_pos = companeros["promedio"].mean()
    return {"promedio": propio["promedio"], "promedio_pct": _percentil(propio["promedio"], plantel["promedio"]),
            "maximo": propio["maximo"], "maximo_pct": _percentil(propio["maximo"], plantel["maximo"]),
            "prom_posicion": misma_pos, "vs_posicion": (propio["promedio"] / misma_pos - 1) * 100 if misma_pos else np.nan,
            "linea": linea, "partidos_validos": int(propio["n"])}


def radar_vs_posicion(registros: pd.DataFrame, jugador: str) -> pd.DataFrame:
    """Para cada métrica: promedio del jugador como % del promedio de su posición (100 = igual)."""
    filas = []
    for m in METRICAS:
        f = ficha_metrica(registros, jugador, m)
        if f:
            filas.append({"metrica": NOMBRE_CORTO[m], "jugador": f["promedio"], "posicion": f["prom_posicion"],
                          "indice": f["promedio"] / f["prom_posicion"] * 100 if f["prom_posicion"] else np.nan,
                          "diferencia": f["vs_posicion"]})
    return pd.DataFrame(filas)


def top_partidos(registros: pd.DataFrame, jugador: str, metrica: str, n: int = 3) -> pd.DataFrame:
    """Los n mejores partidos del jugador en la métrica (valores reales, cualquier duración)."""
    propio = registros[registros["jugador"] == jugador]
    return propio.dropna(subset=[metrica]).nlargest(n, metrica).reset_index(drop=True)


# =============================================================== FUENTE 2: CMJ
def cmj_jugador(jugador: str, progreso=None) -> tuple[pd.DataFrame, list[str]]:
    return vald_api.cmj_jugador(jugador, progreso)


def cmj_equipo(temporada: int, progreso=None) -> tuple[pd.DataFrame, list[str]]:
    return vald_api.cmj_equipo(temporada, progreso)


def resumen_cmj(cmj: pd.DataFrame, metrica: str = "altura_cm") -> dict:
    """Último test vs promedio histórico del jugador, y máximo registrado."""
    if cmj.empty:
        return {}
    serie = cmj.sort_values("fecha_hora")[metrica].dropna()
    ultimo, promedio = serie.iloc[-1], serie.mean()
    mas_alto_mejor = METRICAS_CMJ[metrica][3]
    if metrica == "altura_cm":
        maximo = cmj["altura_max_cm"].max()          # mejor salto de todos
    elif mas_alto_mejor is False:
        maximo = serie.min()                         # en tiempos, el "mejor" es el menor
    else:
        maximo = serie.max()
    return {"ultimo": ultimo, "fecha_ultimo": cmj.sort_values("fecha_hora")["fecha"].iloc[-1],
            "promedio": promedio, "dif_pct": (ultimo / promedio - 1) * 100 if promedio else np.nan,
            "maximo": maximo, "tests": len(serie), "desvio": serie.std()}


# =============================================================== PÁGINA EQUIPO
MIN_JUGADORES_EVALUACION = 5     # una "evaluación del plantel" = día con ≥ 5 jugadores (si no, sería dato individual)
GRUPOS_OFICIALES = ["Liga local", "Internacional", "Copas nacionales"]


def tipo_partido(p: pd.DataFrame) -> pd.Series:
    """Comparable / Alargue / Corto / Amistoso / Juveniles (para colorear y explicar en los gráficos)."""
    tipo = pd.Series("Comparable", index=p.index)
    tipo[p["duracion"] == "Corto"] = "Corto"
    tipo[p["duracion"] == "Alargue"] = "Alargue"
    tipo[p["grupo_torneo"] == "Amistoso"] = "Amistoso"
    tipo[p["grupo_torneo"] == "Juveniles"] = "Juveniles"
    return tipo


def partidos_equipo(temporadas) -> pd.DataFrame:
    p = demanda_por_partido()
    p = p[p["temporada"].isin(temporadas)].copy()
    p["tipo"] = tipo_partido(p)
    return p.reset_index(drop=True)


def demanda_por_torneo(partidos: pd.DataFrame) -> pd.DataFrame:
    """Mediana del TOTAL del equipo por partido, por tipo de torneo (solo partidos comparables)."""
    comp = partidos[partidos["comparable"] == 1]
    t = comp.groupby("grupo_torneo").agg(partidos=("id_partido", "count"), **{m: (m, "median") for m in METRICAS})
    return t.reindex([g for g in GRUPOS_OFICIALES if g in t.index]).reset_index()


def evaluaciones_plantel(cmj_equipo: pd.DataFrame) -> pd.DataFrame:
    """Promedio del plantel en cada día de evaluación (solo días con ≥ MIN_JUGADORES_EVALUACION jugadores)."""
    if cmj_equipo.empty:
        return pd.DataFrame()
    cols = ["altura_cm", "rsi_mod", "potencia_wkg", "potencia_exc_wkg", "tiempo_contraccion_ms"]
    t = cmj_equipo.groupby("fecha").agg(jugadores=("codigo", "nunique"), **{m: (m, "mean") for m in cols}).reset_index()
    return t[t["jugadores"] >= MIN_JUGADORES_EVALUACION].sort_values("fecha").reset_index(drop=True)


def ultima_evaluacion(evaluaciones: pd.DataFrame, metrica: str) -> dict:
    """Promedio de la última evaluación del plantel y su variación % vs la anterior."""
    if evaluaciones.empty:
        return {}
    ult = evaluaciones.iloc[-1]
    ant = evaluaciones.iloc[-2] if len(evaluaciones) > 1 else None
    return {"fecha": ult["fecha"], "valor": ult[metrica], "jugadores": int(ult["jugadores"]),
            "dif_pct": (ult[metrica] / ant[metrica] - 1) * 100 if ant is not None else np.nan}


def cmj_por_posicion(cmj_equipo: pd.DataFrame, temporadas, metrica: str) -> pd.DataFrame:
    """Promedio de la métrica por posición (promedio de los promedios de cada jugador; posición habitual en partidos)."""
    if cmj_equipo.empty:
        return pd.DataFrame(columns=["linea", "posicion", "valor", "jugadores"])
    prom = cmj_equipo.groupby("codigo")[metrica].mean()
    pos = posicion_habitual_jugadores(temporadas)
    t = pd.DataFrame({"valor": prom, "linea": prom.index.map(pos.get)}).dropna(subset=["linea"])
    t = t.groupby("linea").agg(valor=("valor", "mean"), jugadores=("valor", "count")).reset_index()
    t["linea"] = pd.Categorical(t["linea"], LINEAS, ordered=True)
    t = t.sort_values("linea")
    t["posicion"] = t["linea"].map(POSICIONES)
    return t


MIN_TESTS_PLANTEL = 3        # para entrar en los percentiles del CMJ, cada jugador necesita ≥ 3 tests


def percentiles_cmj(cmj_equipo: pd.DataFrame, jugador: str, metrica: str = "altura_cm") -> dict:
    """
    Percentil del jugador en el plantel (mismo período):
      - promedio: su promedio vs el promedio de cada jugador
      - máximo: su mejor salto vs el mejor salto de cada jugador (altura) / su mejor valor (otras)
    Solo jugadores con ≥ MIN_TESTS_PLANTEL tests. En tiempos (menos es mejor) el percentil se invierte.
    """
    if cmj_equipo.empty:
        return {"promedio_pct": np.nan, "maximo_pct": np.nan, "jugadores": 0}
    col_max = "altura_max_cm" if metrica == "altura_cm" else metrica
    mas_alto_mejor = METRICAS_CMJ[metrica][3] is not False
    por_jug = cmj_equipo.groupby("codigo").agg(n=(metrica, "count"), promedio=(metrica, "mean"),
                                               maximo=(col_max, "max" if mas_alto_mejor else "min"))
    plantel = por_jug[por_jug["n"] >= MIN_TESTS_PLANTEL]
    if jugador not in por_jug.index:
        return {"promedio_pct": np.nan, "maximo_pct": np.nan, "jugadores": len(plantel)}
    propio = por_jug.loc[jugador]
    return {"promedio_pct": percentil_en_equipo(propio["promedio"], plantel["promedio"], mas_alto_mejor),
            "maximo_pct": percentil_en_equipo(propio["maximo"], plantel["maximo"], mas_alto_mejor),
            "jugadores": len(plantel)}


METRICAS_RADAR_CMJ = {        # métrica -> nombre corto (las asimetrías no se comparan: el signo es el lado)
    "altura_cm": "Altura", "rsi_mod": "RSI-mod", "potencia_wkg": "Potencia",
    "potencia_exc_wkg": "Potencia excéntrica", "tiempo_contraccion_ms": "T. contracción",
}


def promedios_cmj_plantel(cmj_equipo: pd.DataFrame, metrica: str) -> pd.DataFrame:
    """Promedio de cada jugador del plantel en la métrica (solo jugadores con ≥ MIN_TESTS_PLANTEL tests)."""
    if cmj_equipo.empty:
        return pd.DataFrame(columns=["codigo", "promedio", "tests"])
    t = cmj_equipo.groupby("codigo").agg(promedio=(metrica, "mean"), tests=(metrica, "count")).reset_index()
    return t[t["tests"] >= MIN_TESTS_PLANTEL]


def posicion_habitual_jugadores(temporadas) -> pd.Series:
    """Posición habitual (línea más frecuente en partidos oficiales del período) de cada jugador."""
    r = registros_con_partido()
    r = r[r["temporada"].isin(temporadas) & (r["oficial"] == 1)].dropna(subset=["linea"])
    return r.groupby("jugador")["linea"].agg(lambda s: s.value_counts().index[0])


def radar_cmj_vs_posicion(cmj_equipo: pd.DataFrame, jugador: str, temporadas) -> tuple[pd.DataFrame, str]:
    """
    Diferencia % entre el promedio del jugador y el de los OTROS jugadores de su posición, por métrica.
    En tiempo de contracción (menos = mejor) el signo se invierte: en el radar, hacia afuera = mejor.
    """
    posiciones = posicion_habitual_jugadores(temporadas)
    linea = posiciones.get(jugador)
    if cmj_equipo.empty or linea is None:
        return pd.DataFrame(columns=["metrica", "jugador", "posicion", "diferencia"]), linea
    filas = []
    for m, corto in METRICAS_RADAR_CMJ.items():
        prom = promedios_cmj_plantel(cmj_equipo, m).set_index("codigo")["promedio"]
        if jugador not in prom.index:
            continue
        companeros = prom[(prom.index != jugador) & (prom.index.map(posiciones.get) == linea)]
        if companeros.empty:
            continue
        propio, ref = prom[jugador], companeros.mean()
        dif = (propio / ref - 1) * 100
        if METRICAS_CMJ[m][3] is False:          # menos es mejor: invertir
            dif = -dif
        filas.append({"metrica": corto, "jugador": propio, "posicion": ref, "diferencia": dif,
                      "companeros": len(companeros)})
    return pd.DataFrame(filas), linea


def banda_habitual(cmj: pd.DataFrame, metrica: str) -> tuple[float, float, float]:
    """Media ± 1 desvío del propio jugador (su rango 'habitual')."""
    s = cmj[metrica].dropna()
    return s.mean(), s.mean() - s.std(), s.mean() + s.std()


# =============================================================== CRUCES ENTRE FUENTES
def carga_previa_a_tests(cmj: pd.DataFrame, jugador: str) -> pd.DataFrame:
    """Para cada test CMJ: minutos jugados en partidos de los 7 días previos y días desde el último partido."""
    r = registros_con_partido()
    propio = r[r["jugador"] == jugador][["fecha", "minutos", "rival"]].copy()
    propio["fecha"] = pd.to_datetime(propio["fecha"])
    salida = cmj.copy()
    fechas = pd.to_datetime(salida["fecha"])
    salida["min_7d_previos"] = [
        propio.loc[(propio["fecha"] < f) & (propio["fecha"] >= f - pd.Timedelta(days=DIAS_PREVIOS)), "minutos"].sum()
        for f in fechas]
    ultimo = [propio.loc[propio["fecha"] < f, "fecha"].max() for f in fechas]
    salida["dias_desde_partido"] = [(f - u).days if pd.notna(u) else np.nan for f, u in zip(fechas, ultimo)]
    return salida


def partidos_con_cmj_previo(partidos_jugador: pd.DataFrame, cmj: pd.DataFrame) -> pd.DataFrame:
    """A cada partido le pega el CMJ más reciente ANTERIOR o del mismo día (hasta 30 días antes)."""
    p = partidos_jugador.copy()
    p["_f"] = pd.to_datetime(p["fecha"])
    if cmj.empty:
        p["cmj_fecha"], p["cmj_altura_cm"], p["cmj_rsi_mod"] = None, np.nan, np.nan
        return p.drop(columns="_f")
    c = cmj[["fecha", "altura_cm", "rsi_mod"]].rename(
        columns={"fecha": "cmj_fecha", "altura_cm": "cmj_altura_cm", "rsi_mod": "cmj_rsi_mod"})
    c["_f"] = pd.to_datetime(c["cmj_fecha"])
    unido = pd.merge_asof(p.sort_values("_f"), c.sort_values("_f"), on="_f", direction="backward",
                          tolerance=pd.Timedelta(days=DIAS_CMJ_VIGENTE))
    return unido.drop(columns="_f")


def percentil_en_equipo(valor: float, valores_equipo: pd.Series, mas_alto_mejor=True) -> float:
    """Porcentaje de jugadores del equipo por debajo (o por encima, si menos es mejor) del valor."""
    v = valores_equipo.dropna()
    if v.empty or pd.isna(valor):
        return np.nan
    return ((v < valor).mean() if mas_alto_mejor else (v > valor).mean()) * 100


def correlacion(x: pd.Series, y: pd.Series) -> float:
    datos = pd.concat([x, y], axis=1).dropna()
    return float(datos.corr().iloc[0, 1]) if len(datos) > 2 else float("nan")
