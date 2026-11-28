# Mi perfil condicional · Peñarol

Aplicación web en **Streamlit** para que **cada jugador consulte su propio perfil condicional**:
su participación y demanda física en partidos (GPS STATSports) y la evolución de su
saltabilidad (CMJ, plataformas de fuerza VALD ForceDecks), además de los datos colectivos del
equipo. El staff accede a todos los jugadores.

**Tarea final · Módulo 8 · Máster en Python Avanzado aplicado al Deporte** — Tiago Cigliuti

- **App publicada:** https://app-m8.streamlit.app/
- **Código:** https://github.com/TiagoCigliuti/app_M8
- **Acceso staff:** usuario `admin` · contraseña `admin` (ve a todos los jugadores)
- **Acceso jugador (demo):** usuario `J09` · contraseña `2PDfKp9f` (ve solo sus datos)

---

## Qué hace

| Página | Qué responde | Fuente 1 · base SQLite (GPS) | Fuente 2 · API de VALD (CMJ, en vivo) |
|---|---|---|---|
| **Inicio** | ¿Cuánto juego y cómo está mi salto? | partidos jugados, minutos y % de minutos sobre el total | último CMJ vs mi promedio histórico y mi máximo |
| **Partidos** | ¿Cuánto corro en cada partido y cómo me comparo? | mi demanda real por partido, percentiles en el plantel, radar vs mi posición y top 3 | el CMJ con el que llegué a cada partido |
| **Saltabilidad (CMJ)** | ¿Cómo evoluciona mi salto? | minutos jugados en los 7 días previos a cada test | todos mis tests vs mi rango habitual (media ± 1 DE) |
| **Equipo** | ¿Cómo está el equipo? | total del equipo por partido y mediana por línea | CMJ promedio del plantel por día de evaluación + mi percentil |

En todas las páginas: **tablas** de las dos fuentes, **gráficos interactivos** (Plotly), botón
**Imprimir** y botón **Exportar PDF** (informe con tablas y gráficos, generado con fpdf2).

## Funcionalidades pedidas en la consigna

| Requisito | Cómo está resuelto |
|---|---|
| Login y control de sesión | `controllers/login_controller.py`: usuarios en SQLite con contraseña **hasheada** (SHA-256, comparación con `hmac.compare_digest`); sesión en `st.session_state`; **roles**: el *jugador* solo puede ver sus datos (el jugador mostrado sale de la sesión, no de un filtro), el *staff* elige cualquier jugador; cada página exige login (también si se entra por URL); bloqueo de 30 s tras 3 intentos fallidos; *Cerrar sesión*. |
| Menú y navegación | `controllers/menu_controller.py`: menú lateral propio con `st.page_link` (el automático está oculto en `.streamlit/config.toml`); el staff tiene además un selector de jugador que vale para todas las páginas. |
| ≥ 2 fuentes por página, en tablas | `models/sqlite.py` (base SQLite con el GPS) + `models/vald_api.py` (API REST de VALD, OAuth2), combinadas en `controllers/datos_controller.py`. Cada página muestra una tabla por fuente. |
| Gráficos + imprimir + PDF | `common/graficos.py` (Plotly en pantalla, matplotlib para el PDF), `common/exportar.py` (botones), `common/pdf_generator.py` (fpdf2). |
| Caché | `st.cache_data` en las consultas SQL (1 h), el token de VALD (30 min) y la lista de tests (6 h); `st.cache_resource` como memoria compartida de las métricas de cada test (un test medido no cambia: se descarga una sola vez para todos los usuarios); descargas en paralelo. Medido: perfil de un jugador 11 s → 0,02 s; CMJ de todo el plantel 2026 (412 tests) 95 s → 0,6 s. |
| Publicación | Streamlit Community Cloud (ver abajo). |

## Privacidad y seguridad

- Jugadores identificados solo por **códigos anonimizados** (`J01…J99`); el club autorizó el uso de los datos.
- **Solo jugadores con GPS:** la app recibe un mapa `código → perfil de VALD` armado fuera de la app,
  únicamente con los jugadores que tienen datos GPS. Solo se consultan esos perfiles: los jugadores de
  otras categorías no se piden ni se muestran. La app nunca recibe nombres.
- Las credenciales de VALD y ese mapa están en **secrets** (`.streamlit/secrets.toml` en local,
  *Settings → Secrets* en Streamlit Cloud), nunca en el código ni en GitHub.
- La página *Equipo* no muestra datos individuales de otros jugadores: el CMJ por día solo aparece si se
  evaluaron ≥ 5 jugadores.

## Estructura

```
Tarea_Final_M8/
├── home.py                  # punto de entrada: login + inicio del jugador
├── pages/                   # mis_partidos.py · mi_saltabilidad.py · equipo.py
├── controllers/             # login (roles), menú y lógica de datos (combina las 2 fuentes)
├── models/                  # sqlite.py (fuente 1) · vald_api.py (fuente 2)
├── common/                  # estilos, gráficos, PDF, botones, componentes, configuración
├── data/
│   ├── gps_penarol.db       # base SQLite (generada por init_db.py)
│   ├── init_db.py           # crea la base desde data/fuentes/
│   └── fuentes/             # partidos_unidos.csv (GPS anonimizado) · sedes_partidos.xlsx · usuarios.csv (hashes)
├── .streamlit/config.toml   # tema (negro y amarillo) y menú oculto  (+ secrets.toml, NO se sube)
├── .env                     # parámetros (tiempos de caché, hilos). Sin secretos.
├── requirements.txt
└── README.md
```

Patrón **MVC simplificado** (como el ejemplo del curso): `models` acceden a los datos,
`controllers` aplican la lógica y `pages` solo muestran.

## Datos y criterios

- **GPS:** 108 partidos (2025-2026), 2.054 registros jugador-partido (STATSports), unidos y limpiados con la
  herramienta de la actividad colaborativa del módulo.
- **CMJ:** tests ForceDecks desde 2025 de los 77 jugadores con GPS (≈1.070 tests), consultados en vivo.
- Métricas de partido en **valores reales** (sin normalizar a 90': no se puede saber si quien jugó 61' habría
  sostenido el ritmo). Para comparar de forma justa (promedios, percentiles, radar, posición, líneas) se usan
  solo **partidos completos (≥ 90')**; máximo y top 3 con el valor real de cualquier partido.
- **Equipo:** total del equipo en cada partido (suma de todos los jugadores).
- **Velocidad máxima:** se descartan picos > 36 km/h (errores del GPS).
- **% de minutos** = minutos jugados / suma de la duración de los partidos oficiales del equipo.
- **CMJ:** valor de cada test = promedio de sus saltos; "máximo" = mejor salto registrado; rango habitual =
  media ± 1 desvío del propio jugador. La API devuelve el tiempo de contracción en segundos y el RSI-mod ×100:
  se convierten a ms y m/s (verificado con tests reales).
- Los cruces entre fuentes son **asociaciones descriptivas, no causas**.

## Ejecutar en local

```bash
pip install -r requirements.txt
python data/init_db.py        # solo si hay que regenerar la base
streamlit run home.py
```

Requiere `.streamlit/secrets.toml` con una sección `[vald]` (client_id, client_secret, tenant_id, region)
y otra `[vald_perfiles]` (código = profileId). Ejecutar desde esta carpeta (Streamlit lee `.streamlit/` de
la carpeta actual).

## Publicar en Streamlit Community Cloud

1. Subir esta carpeta a un repositorio de GitHub (el `.gitignore` excluye `.env`, `secrets.toml` y cachés).
2. En [share.streamlit.io](https://share.streamlit.io): *Create app* → repositorio, rama `main`, archivo `home.py`.
3. En *Advanced settings*: **Python 3.12** y, en *Secrets*, pegar el contenido de `.streamlit/secrets.toml`.
