"""
init_db.py — Construye la base SQLite de la app (data/gps_penarol.db).

Fuentes (carpeta data/fuentes/, datos ANONIMIZADOS con códigos J##):
  - partidos_unidos.csv : GPS STATSports de 108 partidos 2025-2026, unido y limpiado
                          con la herramienta de la Actividad Colaborativa M8.
  - sedes_partidos.xlsx : estadio y ciudad de cada partido (revisado por Tiago).
  - usuarios.csv        : cuentas de la app (staff + un usuario por jugador J##), con la
                          contraseña ya convertida en hash SHA-256 (nunca en texto).

Tablas:
  usuarios   (login con rol: "staff" ve todo; "jugador" ve solo sus datos)
  ciudades   (ciudad, lat, lon)
  partidos   (1 fila por partido: fecha, torneo, sede, resultado, duración...)
  registros  (1 fila por jugador y partido: minutos y métricas GPS)
  + vista v_registros (registros + datos del partido, lista para consultar)

Uso:  python data/init_db.py            (recrea la base desde cero)
"""
import hashlib
import sqlite3
from pathlib import Path

import pandas as pd

CARPETA = Path(__file__).resolve().parent
FUENTES = CARPETA / "fuentes"
RUTA_DB = CARPETA / "gps_penarol.db"

# --- Reglas de negocio (acordadas con Tiago en M6/M7/M8) -------------------
GRUPOS_TORNEO = {           # prefijo del torneo -> grupo
    "Apertura": "Liga local", "Intermedio": "Liga local", "Clausura": "Liga local",
    "Finales": "Liga local", "Copa Libertadores": "Internacional",
    "Copa Uruguay": "Copas nacionales", "Supercopa": "Copas nacionales",
    "Serie RdLP": "Amistoso", "Serie Río de la Plata": "Amistoso",
    "Copa de la liga": "Juveniles",
}
NO_OFICIALES = {"Amistoso", "Juveniles"}
MINUTOS_CORTO, MINUTOS_ALARGUE = 85, 120

CODIGOS_LINEA = {           # Posicion 1/2/3 (2026) -> línea
    "ZD": "ZAG", "ZI": "ZAG", "ZC": "ZAG", "ZAG": "ZAG",
    "LD": "LAT", "LI": "LAT",
    "VC": "VOL", "VO": "VOL", "ID": "VOL", "II": "VOL", "CO": "VOL",
    "ED": "EXT", "EI": "EXT", "VD": "EXT", "VI": "EXT", "CI": "EXT",
    "DC": "DEL",
}
CORRECCION_POSICION_2025 = {"J23": "LAT"}     # figura ZAG pero jugó de lateral
MINUTOS_TITULAR = 45                          # "Banco" con minutos -> Titular / Suplente

METRICAS = {                # columna del CSV -> nombre en la base
    "Total Distance": "distancia",
    "Distance Zone 4 - Zone 6 (Absolute)": "hsr",
    "High Speed Running (Absolute)": "sprint_m",
    "Entries Zone 5 (Absolute)": "sprints_n",
    "Accelerations (Absolute)": "acc",
    "Decelerations (Absolute)": "dec",
    "Max Speed": "vel_max",
}

ESQUEMA = """
DROP VIEW IF EXISTS v_registros;
DROP TABLE IF EXISTS registros;
DROP TABLE IF EXISTS partidos;
DROP TABLE IF EXISTS ciudades;
DROP TABLE IF EXISTS usuarios;

CREATE TABLE usuarios (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario    TEXT NOT NULL UNIQUE,
    nombre     TEXT NOT NULL,
    rol        TEXT NOT NULL CHECK (rol IN ('staff', 'jugador')),
    jugador    TEXT,                        -- código J## (solo rol jugador)
    clave_hash TEXT NOT NULL,
    activo     INTEGER NOT NULL DEFAULT 1,
    CHECK (rol = 'staff' OR jugador IS NOT NULL)
);

CREATE TABLE ciudades (
    ciudad TEXT PRIMARY KEY,
    lat    REAL NOT NULL,
    lon    REAL NOT NULL
);

CREATE TABLE partidos (
    id_partido   INTEGER PRIMARY KEY,
    fecha        TEXT NOT NULL,             -- AAAA-MM-DD
    temporada    INTEGER NOT NULL,
    torneo       TEXT NOT NULL,
    grupo_torneo TEXT NOT NULL,
    oficial      INTEGER NOT NULL,          -- 0 = amistoso / juveniles
    rival        TEXT NOT NULL,
    condicion    TEXT NOT NULL CHECK (condicion IN ('Local', 'Visitante', 'Neutral')),
    resultado    TEXT CHECK (resultado IN ('Victoria', 'Empate', 'Derrota')),
    estadio      TEXT,
    ciudad       TEXT NOT NULL REFERENCES ciudades(ciudad),
    minutos_max  REAL,
    duracion     TEXT NOT NULL CHECK (duracion IN ('Normal', 'Corto', 'Alargue')),
    comparable   INTEGER NOT NULL,          -- oficial y de duración normal
    archivo      TEXT NOT NULL UNIQUE
);

CREATE TABLE registros (
    id_partido INTEGER NOT NULL REFERENCES partidos(id_partido),
    jugador    TEXT NOT NULL,               -- código anonimizado J##
    condicion  TEXT,                        -- Titular / Suplente / Banco
    linea      TEXT,                        -- ZAG / LAT / VOL / EXT / DEL
    minutos    REAL,
    distancia  REAL, hsr REAL, sprint_m REAL, sprints_n REAL,
    acc        REAL, dec REAL, vel_max REAL,
    PRIMARY KEY (id_partido, jugador)
);

CREATE INDEX idx_partidos_fecha ON partidos(fecha);
CREATE INDEX idx_registros_jugador ON registros(jugador);

CREATE VIEW v_registros AS
SELECT r.*, p.fecha, p.temporada, p.torneo, p.grupo_torneo, p.oficial, p.rival,
       p.condicion AS localia, p.resultado, p.estadio, p.ciudad, p.duracion, p.comparable
FROM registros r JOIN partidos p USING (id_partido);
"""


def hash_clave(clave: str) -> str:
    """SHA-256 de la contraseña: en la base nunca queda la contraseña en texto."""
    return hashlib.sha256(clave.encode("utf-8")).hexdigest()


def grupo_de(torneo: str) -> str:
    for prefijo, grupo in GRUPOS_TORNEO.items():
        if str(torneo).startswith(prefijo):
            return grupo
    return "Otro"


def linea_del_partido(fila):
    """2026: línea más repetida entre Posicion 1-3 (si las 3 difieren, Posicion 1).
    Sin dato o 2025: la posición principal (con la corrección de J23 en 2025)."""
    lineas = [CODIGOS_LINEA.get(str(fila.get(c)).strip()) for c in ["Posicion 1", "Posicion 2", "Posicion 3"]]
    lineas = [l for l in lineas if l]
    if lineas:
        conteo = pd.Series(lineas).value_counts()
        return conteo.index[0] if conteo.iloc[0] > 1 else lineas[0]
    if fila["temporada"] == 2025 and fila["jugador"] in CORRECCION_POSICION_2025:
        return CORRECCION_POSICION_2025[fila["jugador"]]
    return fila.get("Player Primary Position")


def condicion_jugador(fila):
    """'Banco' con minutos o condición vacía -> se decide por minutos (regla M6)."""
    c, m = fila["Condicion Jugador"], fila["minutos"]
    if (pd.isna(c) or c == "Banco") and m > 0:
        return "Titular" if m >= MINUTOS_TITULAR else "Suplente"
    return c


def leer_sedes():
    """Sedes revisadas por Tiago. Regla: el ESTADIO manda sobre la ciudad
    (si un estadio aparece con varias ciudades, gana la de los datos de 2026)."""
    sedes = pd.read_excel(FUENTES / "sedes_partidos.xlsx", sheet_name="sedes")
    ciudades = pd.read_excel(FUENTES / "sedes_partidos.xlsx", sheet_name="ciudades")
    conocidos = sedes[~sedes["estadio"].isin(["¿?", "s/d"])]
    fiable = conocidos.sort_values("origen", key=lambda s: s != "CSV 2026")
    ciudad_de_estadio = fiable.drop_duplicates("estadio").set_index("estadio")["ciudad"]
    sedes["ciudad"] = sedes["estadio"].map(ciudad_de_estadio).fillna(sedes["ciudad"])
    sedes["estadio"] = sedes["estadio"].where(~sedes["estadio"].isin(["¿?", "s/d"]))
    return sedes, ciudades[["ciudad", "lat", "lon"]]


def construir():
    datos = pd.read_csv(FUENTES / "partidos_unidos.csv", parse_dates=["fecha_archivo"])
    datos.columns = datos.columns.str.replace(r"\s+", " ", regex=True).str.strip()
    datos = datos.rename(columns={"Player Name": "jugador", "Total Time": "minutos", **METRICAS})
    sedes, ciudades = leer_sedes()

    # --- partidos -----------------------------------------------------------
    p = (datos.groupby("archivo_origen")
         .agg(fecha=("fecha_archivo", "first"), temporada=("temporada", "first"),
              torneo=("Torneo", "first"), rival=("Rival", "first"),
              resultado=("Resultado", "first"), minutos_max=("minutos", "max"))
         .reset_index().sort_values("fecha").reset_index(drop=True))
    p = p.merge(sedes[["archivo", "condicion", "estadio", "ciudad"]],
                left_on="archivo_origen", right_on="archivo", how="left")
    assert p["ciudad"].notna().all(), "Hay partidos sin sede"
    p["id_partido"] = range(1, len(p) + 1)
    p["fecha"] = p["fecha"].dt.strftime("%Y-%m-%d")
    p["condicion"] = p["condicion"].map({"L": "Local", "V": "Visitante", "N": "Neutral"})
    p["grupo_torneo"] = p["torneo"].map(grupo_de)
    p["oficial"] = (~p["grupo_torneo"].isin(NO_OFICIALES)).astype(int)
    p["duracion"] = "Normal"
    p.loc[p["minutos_max"] < MINUTOS_CORTO, "duracion"] = "Corto"
    p.loc[p["minutos_max"] > MINUTOS_ALARGUE, "duracion"] = "Alargue"
    p["comparable"] = ((p["oficial"] == 1) & (p["duracion"] == "Normal")).astype(int)

    # --- registros ----------------------------------------------------------
    r = datos.merge(p[["archivo_origen", "id_partido"]], on="archivo_origen")
    r["linea"] = r.apply(linea_del_partido, axis=1)
    r["condicion"] = r.apply(condicion_jugador, axis=1)

    # --- escribir -----------------------------------------------------------
    if RUTA_DB.exists():
        RUTA_DB.unlink()
    with sqlite3.connect(RUTA_DB) as con:
        con.executescript(ESQUEMA)
        usuarios = pd.read_csv(FUENTES / "usuarios.csv", dtype=str).fillna({"jugador": ""})
        usuarios["jugador"] = usuarios["jugador"].replace("", None)
        usuarios.to_sql("usuarios", con, if_exists="append", index=False)
        ciudades.to_sql("ciudades", con, if_exists="append", index=False)
        p[["id_partido", "fecha", "temporada", "torneo", "grupo_torneo", "oficial", "rival",
           "condicion", "resultado", "estadio", "ciudad", "minutos_max", "duracion",
           "comparable", "archivo_origen"]].rename(columns={"archivo_origen": "archivo"}) \
            .to_sql("partidos", con, if_exists="append", index=False)
        r[["id_partido", "jugador", "condicion", "linea", "minutos", *METRICAS.values()]] \
            .to_sql("registros", con, if_exists="append", index=False)
        con.execute("PRAGMA foreign_keys = ON")
        assert not con.execute("PRAGMA foreign_key_check").fetchall(), "Claves foráneas rotas"

    print(f"Base creada: {RUTA_DB.name}")
    print(f"  partidos: {len(p)} ({p['comparable'].sum()} comparables) · registros: {len(r)} · "
          f"jugadores: {r['jugador'].nunique()} · ciudades: {len(ciudades)} · usuarios: {len(usuarios)}")
    return p, r


if __name__ == "__main__":
    construir()
