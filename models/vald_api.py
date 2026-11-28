"""
models/vald_api.py — FUENTE 2: API externa de VALD (ForceDecks), consultada EN VIVO.

Seguridad y privacidad:
  - Credenciales y tenant en st.secrets["vald"] (archivo .streamlit/secrets.toml en local;
    "Secrets" en Streamlit Cloud). Nunca en el código ni en GitHub.
  - st.secrets["vald_perfiles"] = {código J##: profileId de VALD}, SOLO de jugadores que
    tienen GPS. La app pide a VALD únicamente los tests de esos perfiles: jugadores de
    otras categorías no se consultan ni se muestran. La app nunca recibe nombres.

Flujo de la API (OAuth2 "client credentials"):
  1. POST auth.prd.vald.com/oauth/token -> token (válido un rato; se reutiliza 30 min)
  2. GET  /tests?tenantId&profileId&modifiedFromUtc -> tests del jugador (paginado)
  3. GET  /v2019q3/teams/{tenant}/tests/{testId}/trials -> saltos y métricas de cada test

Caché:
  - lista de tests de un jugador: 6 h (puede haber tests nuevos)
  - métricas de cada test: en memoria compartida (st.cache_resource): un test ya medido
    no cambia, así que se descarga UNA sola vez para todos los usuarios.
  - Se descargan varios tests en paralelo (hilos) porque cada uno tarda ~1 s.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests
import streamlit as st

from common.config import CACHE_TTL_VALD_TESTS, VALD_DESDE, VALD_HILOS

URL_TOKEN = "https://auth.prd.vald.com/oauth/token"
DESDE = VALD_DESDE
HILOS = VALD_HILOS
DESFASE_UTC_URUGUAY = pd.Timedelta(hours=-3)

# (resultado VALD, lado) -> (columna, factor de conversión). Los factores corrigen unidades
# que la API devuelve distintas a la etiqueta (verificado con un test real):
#   tiempo de contracción viene en segundos -> ms; RSI-mod viene x100 -> m/s.
METRICAS_VALD = {
    ("JUMP_HEIGHT_IMP_MOM", "Trial"): ("altura_cm", 1),
    ("RSI_MODIFIED_IMP_MOM", "Trial"): ("rsi_mod", 0.01),
    ("BODYMASS_RELATIVE_TAKEOFF_POWER", "Trial"): ("potencia_wkg", 1),
    ("CONTRACTION_TIME", "Trial"): ("tiempo_contraccion_ms", 1000),
    ("BODYMASS_RELATIVE_ECCENTRIC_PEAK_POWER", "Trial"): ("potencia_exc_wkg", 1),
    ("CONCENTRIC_IMPULSE", "Asym"): ("asim_impulso_pct", 1),
    ("PEAK_LANDING_FORCE", "Asym"): ("asim_aterrizaje_pct", 1),
}
COLUMNAS_CMJ = [c for c, _ in METRICAS_VALD.values()]

# clave -> (nombre, unidad, decimales, ¿más alto es mejor?)
NOMBRES_CMJ = {
    "altura_cm": ("Altura de salto (Imp-Mom)", "cm", 1, True),
    "rsi_mod": ("RSI modificado", "m/s", 2, True),
    "potencia_wkg": ("Potencia pico / peso", "W/kg", 1, True),
    "tiempo_contraccion_ms": ("Tiempo de contracción", "ms", 0, False),
    "potencia_exc_wkg": ("Potencia pico excéntrica / peso", "W/kg", 1, True),
    "asim_impulso_pct": ("Asimetría impulso concéntrico", "%", 1, None),
    "asim_aterrizaje_pct": ("Asimetría fuerza de aterrizaje", "%", 1, None),
}


class ErrorVALD(Exception):
    """Error de la API de VALD con un mensaje claro para mostrar en la app."""


def _config():
    try:
        return st.secrets["vald"], dict(st.secrets["vald_perfiles"])
    except (KeyError, FileNotFoundError) as e:
        raise ErrorVALD("Faltan las credenciales de VALD en los secretos de la app.") from e


def _host(region: str) -> str:
    return f"https://prd-{region}-api-extforcedecks.valdperformance.com"


@st.cache_data(ttl=1800, show_spinner=False)
def _token() -> str:
    vald, _ = _config()
    r = requests.post(URL_TOKEN, timeout=30, data={
        "grant_type": "client_credentials", "client_id": vald["client_id"],
        "client_secret": vald["client_secret"], "audience": "vald-api-external"})
    if r.status_code in (400, 401, 403):
        raise ErrorVALD("VALD rechazó las credenciales (revisar client_id / client_secret).")
    r.raise_for_status()
    return r.json()["access_token"]


def _get(url: str, params: dict | None = None):
    r = requests.get(url, headers={"Authorization": f"Bearer {_token()}"}, params=params, timeout=60)
    if r.status_code == 429:
        raise ErrorVALD("VALD limitó la cantidad de consultas (429). Probá de nuevo en un minuto.")
    r.raise_for_status()
    return r.json() if r.status_code != 204 and r.text.strip() else None


def jugadores_con_vald() -> list[str]:
    """Códigos J## que tienen perfil en VALD (y GPS)."""
    return sorted(_config()[1])


@st.cache_data(ttl=CACHE_TTL_VALD_TESTS, show_spinner=False)
def tests_cmj(codigo: str) -> pd.DataFrame:
    """Lista de tests CMJ del jugador (sin métricas). Paginado por fecha de modificación."""
    vald, perfiles = _config()
    if codigo not in perfiles:
        return pd.DataFrame(columns=["testId", "codigo", "fecha_hora", "fecha", "peso_kg"])
    tests, desde = [], DESDE
    while True:
        datos = _get(f"{_host(vald['region'])}/tests", {
            "tenantId": vald["tenant_id"], "profileId": perfiles[codigo], "modifiedFromUtc": desde})
        lote = (datos or {}).get("tests", [])
        if not lote:
            break
        tests += lote
        if lote[-1]["modifiedDateUtc"] == desde:
            break
        desde = lote[-1]["modifiedDateUtc"]
    t = pd.DataFrame(tests)
    if t.empty:
        return pd.DataFrame(columns=["testId", "codigo", "fecha_hora", "fecha", "peso_kg"])
    t = t[(t["testType"] == "CMJ") & (t["profileId"] == perfiles[codigo])].drop_duplicates("testId")
    t["codigo"] = codigo
    t["fecha_hora"] = pd.to_datetime(t["recordedDateUtc"]).dt.tz_localize(None) + DESFASE_UTC_URUGUAY
    t["fecha"] = t["fecha_hora"].dt.strftime("%Y-%m-%d")
    t["peso_kg"] = t["weight"]
    return t[["testId", "codigo", "fecha_hora", "fecha", "peso_kg"]].sort_values("fecha_hora").reset_index(drop=True)


@st.cache_resource(show_spinner=False)
def _almacen_saltos() -> dict:
    """Memoria compartida: testId -> lista de saltos con sus métricas (un test medido no cambia)."""
    return {}


def _descargar_saltos(region: str, tenant: str, test_id: str) -> list[dict]:
    datos = _get(f"{_host(region)}/v2019q3/teams/{tenant}/tests/{test_id}/trials") or []
    saltos = []
    for trial in datos:
        fila = {}
        for res in trial.get("results", []):
            clave = (res["definition"]["result"], res.get("limb"))
            if clave in METRICAS_VALD:
                col, factor = METRICAS_VALD[clave]
                fila[col] = res["value"] * factor if res.get("value") is not None else np.nan
        if fila:
            saltos.append(fila)
    return saltos


def metricas_de_tests(tests: pd.DataFrame, progreso=None) -> tuple[pd.DataFrame, list[str]]:
    """
    Devuelve una fila por test con:
      - cada métrica = PROMEDIO de los saltos del test
      - altura_max_cm = mejor salto del test
    Descarga en paralelo solo los tests que todavía no están en memoria.
    """
    vald, _ = _config()
    almacen, errores = _almacen_saltos(), []
    faltan = [tid for tid in tests["testId"] if tid not in almacen]
    if faltan:
        with ThreadPoolExecutor(max_workers=HILOS) as pool:
            futuros = {pool.submit(_descargar_saltos, vald["region"], vald["tenant_id"], tid): tid for tid in faltan}
            for i, fut in enumerate(as_completed(futuros), start=1):
                tid = futuros[fut]
                try:
                    almacen[tid] = fut.result()
                except Exception as e:                       # un test que falla no frena el resto
                    errores.append(f"{type(e).__name__}")
                if progreso:
                    progreso(i / len(faltan))
    filas = []
    for t in tests.itertuples():
        saltos = pd.DataFrame(almacen.get(t.testId, []), columns=COLUMNAS_CMJ)
        if saltos.empty:
            continue
        fila = saltos.mean(numeric_only=True).to_dict()
        fila.update(testId=t.testId, codigo=t.codigo, fecha=t.fecha, fecha_hora=t.fecha_hora,
                    peso_kg=t.peso_kg, saltos=len(saltos), altura_max_cm=saltos["altura_cm"].max())
        filas.append(fila)
    columnas = ["testId", "codigo", "fecha", "fecha_hora", "saltos", "peso_kg", "altura_max_cm", *COLUMNAS_CMJ]
    return pd.DataFrame(filas, columns=columnas), sorted(set(errores))


def cmj_jugador(codigo: str, progreso=None) -> tuple[pd.DataFrame, list[str]]:
    return metricas_de_tests(tests_cmj(codigo), progreso)


def cmj_equipo(temporada: int, progreso=None) -> tuple[pd.DataFrame, list[str]]:
    """CMJ de todos los jugadores con GPS en una temporada (la 1.ª vez tarda: ~1 s por test)."""
    listas = []
    with ThreadPoolExecutor(max_workers=HILOS) as pool:
        for df in pool.map(tests_cmj_sin_contexto, jugadores_con_vald()):
            listas.append(df)
    tests = pd.concat(listas, ignore_index=True)
    tests = tests[tests["fecha"].str.startswith(str(temporada))]
    return metricas_de_tests(tests, progreso)


def tests_cmj_sin_contexto(codigo: str) -> pd.DataFrame:
    """Envoltura para llamar a tests_cmj desde hilos (la caché de Streamlit funciona igual)."""
    return tests_cmj(codigo)
