"""
common/graficos.py — Gráficos de la app.

- Plotly (interactivos) para mostrar en pantalla: zoom, tooltip con el detalle.
- Matplotlib (imagen PNG) para el PDF: Plotly necesita un navegador (kaleido)
  para exportar imágenes, y eso no está disponible en Streamlit Cloud.
Colores del club: negro y amarillo (+ grises).
"""
import io

import matplotlib
matplotlib.use("Agg")                       # sin ventana: solo genera imágenes
import matplotlib.patches  # noqa: E402  (leyendas del PDF)
import matplotlib.ticker  # noqa: E402
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

NEGRO, AMARILLO, GRIS, GRIS_CLARO = "#141414", "#FFCB04", "#8A8A8A", "#D9D9D9"
COLOR_TEMPORADA = {"2025": GRIS, "2026": AMARILLO}
COLOR_RESULTADO = {"Victoria": AMARILLO, "Empate": GRIS, "Derrota": NEGRO}
COLOR_LINEA = {"ZAG": NEGRO, "LAT": "#4D4D4D", "VOL": AMARILLO, "EXT": "#B38F00", "DEL": GRIS}


def _estilo(fig, alto=380):
    fig.update_layout(template="plotly_white", height=alto, margin=dict(l=10, r=10, t=40, b=10),
                      legend=dict(orientation="h", y=1.1, x=0), font=dict(size=13),
                      hoverlabel=dict(bgcolor="white"),
                      separators=",.")      # formato español en ejes y tooltips: 9.487 / 32,1
    return fig


# ======================================================================= PLOTLY
def evolucion(df: pd.DataFrame, y: str, etiqueta: str, hover: dict, ventana: int = 5):
    """Serie partido a partido (color por temporada) + media móvil."""
    d = df.sort_values("fecha").assign(temporada=lambda x: x["temporada"].astype(str))
    d["media_movil"] = d[y].rolling(ventana, min_periods=1).mean()
    fig = px.scatter(d, x="fecha", y=y, color="temporada", color_discrete_map=COLOR_TEMPORADA,
                     hover_data={**hover, "temporada": False, y: ":.1f"}, labels={y: etiqueta, "fecha": ""})
    fig.update_traces(marker=dict(size=10, line=dict(width=1, color=NEGRO)))
    fig.add_trace(go.Scatter(x=d["fecha"], y=d["media_movil"], mode="lines", name=f"Media móvil ({ventana})",
                             line=dict(color=NEGRO, width=2.5), hoverinfo="skip"))
    return _estilo(fig)


def evolucion_jugador(df: pd.DataFrame, y: str, etiqueta: str, ventana: int = 5):
    """Valor REAL de cada partido: amarillo = completo (≥ 90'), gris = parcial. Media móvil de TODOS los partidos."""
    d = df.sort_values("fecha").copy()
    d["tipo"] = np.where(d["completo"], "Completo (≥ 90')", "Parcial (< 90')")
    fig = px.scatter(d, x="fecha", y=y, color="tipo",
                     color_discrete_map={"Completo (≥ 90')": AMARILLO, "Parcial (< 90')": GRIS},
                     hover_data={"rival": True, "torneo": True, "minutos": ":.0f", "tipo": False, y: ":,.0f"},
                     labels={y: etiqueta, "fecha": "", "tipo": ""})
    fig.update_traces(marker=dict(size=10, line=dict(width=1, color=NEGRO)))
    fig.add_trace(go.Scatter(x=d["fecha"], y=d[y].rolling(ventana, min_periods=1).mean(), mode="lines",
                             name=f"Media móvil ({ventana} partidos)", line=dict(color=NEGRO, width=2.5),
                             hoverinfo="skip"))
    return _estilo(fig)


def evolucion_equipo(df: pd.DataFrame, y: str, etiqueta: str, ventana: int = 5):
    """Total del equipo en cada partido: amarillo = comparable, gris = no comparable (motivo en el tooltip).
    La media móvil usa solo los comparables."""
    d = df.sort_values("fecha").copy()
    d["grupo"] = np.where(d["tipo"] == "Comparable", "Comparable", "No comparable")
    fig = px.scatter(d, x="fecha", y=y, color="grupo",
                     color_discrete_map={"Comparable": AMARILLO, "No comparable": GRIS},
                     hover_data={"rival": True, "torneo": True, "tipo": True, "grupo": False, y: ":,.0f"},
                     labels={y: etiqueta, "fecha": "", "grupo": "", "tipo": "Tipo"})
    fig.update_traces(marker=dict(size=10, line=dict(width=1, color=NEGRO)))
    comp = d[d["grupo"] == "Comparable"]
    if len(comp):
        fig.add_trace(go.Scatter(x=comp["fecha"], y=comp[y].rolling(ventana, min_periods=1).mean(), mode="lines",
                                 name=f"Media móvil ({ventana} comparables)", line=dict(color=NEGRO, width=2.5),
                                 hoverinfo="skip"))
    return _estilo(fig)


def barras_simples(t: pd.DataFrame, x: str, y: str, etiqueta: str, n_col: str | None = None, dec: int = 0, alto=340):
    """Barras amarillas con el valor arriba (y la cantidad 'n' debajo de cada categoría si se indica)."""
    # n en una segunda línea más chica y gris (con <sub> Plotly la superponía con el nombre)
    etiquetas_x = ([f"{c}<br><span style='font-size:11px;color:#777'>n = {n}</span>"
                    for c, n in zip(t[x], t[n_col])] if n_col else list(t[x]))
    textos = [f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".") for v in t[y]]
    fig = go.Figure(go.Bar(x=etiquetas_x, y=t[y], marker_color=AMARILLO, marker_line=dict(color=NEGRO, width=1),
                           text=textos, textposition="outside", customdata=textos,
                           hovertemplate="%{customdata}<extra></extra>"))
    fig.update_layout(yaxis_title=etiqueta, xaxis_title="", showlegend=False)
    fig = _estilo(fig, alto)
    fig.update_yaxes(range=[0, float(t[y].max()) * 1.15 if len(t) else 1])
    fig.update_xaxes(tickangle=0, automargin=True)        # etiquetas siempre horizontales
    return fig


def evolucion_cmj(cmj: pd.DataFrame, y: str, etiqueta: str, media: float, bajo: float, alto: float):
    """Tests CMJ del jugador con su banda habitual (media ± 1 desvío)."""
    d = cmj.sort_values("fecha_hora")
    fig = go.Figure()
    fig.add_hrect(y0=bajo, y1=alto, fillcolor=AMARILLO, opacity=0.18, line_width=0,
                  annotation_text="su rango habitual (media ± 1 DE)", annotation_position="top left")
    fig.add_hline(y=media, line=dict(color=NEGRO, dash="dash", width=1.2))
    fig.add_trace(go.Scatter(x=d["fecha_hora"], y=d[y], mode="lines+markers", name=etiqueta,
                             line=dict(color=NEGRO, width=1.5),
                             marker=dict(size=10, color=AMARILLO, line=dict(width=1.5, color=NEGRO)),
                             customdata=d[["fecha", "saltos"]].values,
                             hovertemplate="%{customdata[0]}<br>" + etiqueta + ": %{y:.2f}"
                                           "<br>saltos en el test: %{customdata[1]}<extra></extra>"))
    fig.update_layout(yaxis_title=etiqueta, xaxis_title="", showlegend=False)
    return _estilo(fig)


COLOR_CONDICION = {"Titular": AMARILLO, "Suplente": GRIS}


def minutos_por_partido(df: pd.DataFrame, alto=300):
    """Barras: minutos jugados en cada partido (amarillo = titular, gris = suplente)."""
    d = df.sort_values("fecha").assign(condicion=lambda x: x["condicion"].fillna("Suplente"))
    fig = px.bar(d, x="fecha", y="minutos", color="condicion", color_discrete_map=COLOR_CONDICION,
                 hover_data={"rival": True, "torneo": True, "minutos": ":.0f", "condicion": True},
                 labels={"minutos": "Minutos", "fecha": "", "condicion": ""})
    fig.update_traces(marker_line=dict(color=NEGRO, width=0.6))
    fig.add_hline(y=90, line=dict(color=NEGRO, dash="dot", width=1))
    fig.update_layout(bargap=0.25)
    return _estilo(fig, alto)


def dispersion(df: pd.DataFrame, x: str, y: str, etx: str, ety: str, hover=None, color=None, tendencia=True):
    d = df.dropna(subset=[x, y])
    mapa = COLOR_TEMPORADA if color == "temporada" else COLOR_RESULTADO if color == "resultado" else None
    if color == "temporada":
        d = d.assign(temporada=d["temporada"].astype(str))
    fig = px.scatter(d, x=x, y=y, color=color, color_discrete_map=mapa, hover_data=hover,
                     labels={x: etx, y: ety})
    fig.update_traces(marker=dict(size=10, color=None if color else AMARILLO, line=dict(width=1, color=NEGRO)))
    if tendencia and len(d) > 2:
        pendiente, corte = np.polyfit(d[x], d[y], 1)
        xs = np.linspace(d[x].min(), d[x].max(), 50)
        fig.add_trace(go.Scatter(x=xs, y=pendiente * xs + corte, mode="lines", name="Tendencia",
                                 line=dict(color=NEGRO, dash="dash")))
    return _estilo(fig)


def barras_vs_linea(perfil: pd.DataFrame, x_titulo="Diferencia con la mediana de su línea (%)"):
    d = perfil.dropna(subset=["diferencia_%"])
    colores = [AMARILLO if v >= 0 else GRIS for v in d["diferencia_%"]]
    fig = go.Figure(go.Bar(x=d["diferencia_%"], y=d["metrica"], orientation="h", marker_color=colores,
                           marker_line=dict(color=NEGRO, width=1),
                           text=[f"{v:+.0f}%" for v in d["diferencia_%"]], textposition="outside"))
    fig.add_vline(x=0, line_color=NEGRO)
    fig.update_layout(xaxis_title=x_titulo, yaxis_title="")
    return _estilo(fig, 320)


def _rango_radar(dif) -> tuple[float, float]:
    """Rango del eje: siempre incluye el 0 (= su posición), con un poco de margen."""
    bajo = min(-20.0, float(np.nanmin(dif)) - 10)
    alto = max(20.0, float(np.nanmax(dif)) + 10)
    return bajo, alto


def posicion_en_plantel(t: pd.DataFrame, jugador: str, etiqueta: str, dec: int = 1):
    """Un punto por jugador del plantel (sin códigos) y el jugador resaltado. t: codigo, promedio."""
    otros = t[t["codigo"] != jugador]
    propio = t[t["codigo"] == jugador]
    jitter = np.random.default_rng(1).uniform(-0.25, 0.25, len(otros))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=otros["promedio"], y=jitter, mode="markers", name="Plantel",
                             marker=dict(size=11, color=GRIS_CLARO, line=dict(color=GRIS, width=1)),
                             hovertemplate=f"%{{x:.{dec}f}}<extra></extra>"))
    mediana = t["promedio"].median()
    fig.add_vline(x=mediana, line=dict(color=NEGRO, dash="dot", width=1),
                  annotation_text=f"mediana plantel: {mediana:.{dec}f}".replace(".", ","), annotation_position="top")
    if len(propio):
        fig.add_trace(go.Scatter(x=propio["promedio"], y=[0], mode="markers+text", name=jugador,
                                 marker=dict(size=22, color=AMARILLO, symbol="star", line=dict(color=NEGRO, width=1.5)),
                                 text=[f"{propio['promedio'].iloc[0]:.{dec}f}".replace(".", ",")], textposition="bottom center",
                                 hovertemplate=f"%{{x:.{dec}f}}<extra></extra>"))
    fig.update_yaxes(visible=False, range=[-0.8, 0.8])
    fig.update_layout(xaxis_title=etiqueta, showlegend=False)
    return _estilo(fig, 260)


def radar(t: pd.DataFrame, nombre_jugador: str, nombre_posicion: str):
    """Radar de la DIFERENCIA % con el promedio de su posición (línea gris = 0% = igual a su posición)."""
    etiquetas = list(t["metrica"]) + [t["metrica"].iloc[0]]
    valores = list(t["diferencia"]) + [t["diferencia"].iloc[0]]
    bajo, alto = _rango_radar(t["diferencia"])
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(r=[0] * len(etiquetas), theta=etiquetas, name=f"Promedio {nombre_posicion} (0%)",
                                  line=dict(color=GRIS, dash="dash"), hoverinfo="skip"))
    fig.add_trace(go.Scatterpolar(r=valores, theta=etiquetas, name=nombre_jugador, fill="toself",
                                  fillcolor="rgba(255,203,4,0.45)", line=dict(color=NEGRO, width=2),
                                  marker=dict(color=AMARILLO, size=8, line=dict(color=NEGRO, width=1)),
                                  text=[f"{v:+.1f}%".replace(".", ",") for v in valores],
                                  hovertemplate="%{theta}: %{text} vs su posición<extra></extra>"))
    fig.update_layout(polar=dict(radialaxis=dict(range=[bajo, alto], ticksuffix="%", gridcolor=GRIS_CLARO,
                                                 angle=90, tickfont=dict(size=10), nticks=5),
                                 angularaxis=dict(gridcolor=GRIS_CLARO, tickfont=dict(size=12))),
                      showlegend=True)
    fig = _estilo(fig, 420)
    fig.update_layout(margin=dict(l=60, r=60, t=50, b=30))
    return fig


def barras_lineas(t: pd.DataFrame, y: str, etiqueta: str):
    """Mediana de cada línea (jugador en partido completo, valores reales), por temporada."""
    d = t.assign(temporada=t["temporada"].astype(str), linea=t["linea"].astype(str))
    fig = px.bar(d, x="linea", y=y, color="temporada", barmode="group", color_discrete_map=COLOR_TEMPORADA,
                 labels={y: etiqueta, "linea": "Línea"}, text_auto=",.0f")
    fig.update_traces(marker_line=dict(color=NEGRO, width=1))
    return _estilo(fig, 360)


def cmj_por_evaluacion(t: pd.DataFrame, y: str, etiqueta: str):
    """Promedio del equipo en cada día de evaluación (tamaño = jugadores evaluados)."""
    fig = px.scatter(t, x="fecha", y=y, size="jugadores", size_max=22, hover_data={"jugadores": True},
                     labels={y: etiqueta, "fecha": ""})
    fig.update_traces(marker=dict(color=AMARILLO, line=dict(width=1, color=NEGRO)))
    fig.add_trace(go.Scatter(x=t["fecha"], y=t[y].rolling(5, min_periods=1).mean(), mode="lines",
                             name="Media móvil (5)", line=dict(color=NEGRO, width=2), hoverinfo="skip"))
    return _estilo(fig)


# =================================================================== MATPLOTLIB
def _png(fig) -> bytes:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    return buffer.getvalue()


def _ejes(ancho=9, alto=3.2):
    fig, ax = plt.subplots(figsize=(ancho, alto))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color=GRIS_CLARO, lw=0.6)
    return fig, ax


def png_evolucion(df, y, etiqueta, ventana=5) -> bytes:
    d = df.sort_values("fecha").copy()
    d["fecha"] = pd.to_datetime(d["fecha"])
    fig, ax = _ejes()
    for temp, g in d.groupby("temporada"):
        ax.scatter(g["fecha"], g[y], s=26, color=COLOR_TEMPORADA.get(str(temp), GRIS),
                   edgecolor=NEGRO, lw=0.6, label=str(temp), zorder=3)
    ax.plot(d["fecha"], d[y].rolling(ventana, min_periods=1).mean(), color=NEGRO, lw=1.8,
            label=f"Media móvil ({ventana})")
    ax.set_ylabel(etiqueta)
    ax.legend(frameon=False, ncol=3, fontsize=8, loc="upper left")
    return _png(fig)


def png_evolucion_jugador(df, y, etiqueta, ventana=5) -> bytes:
    d = df.sort_values("fecha").copy()
    d["fecha"] = pd.to_datetime(d["fecha"])
    fig, ax = _ejes()
    for completo, color, nombre in [(True, AMARILLO, "Completo (≥ 90')"), (False, GRIS, "Parcial (< 90')")]:
        g = d[d["completo"] == completo]
        ax.scatter(g["fecha"], g[y], s=26, color=color, edgecolor=NEGRO, lw=0.6, label=nombre, zorder=3)
    ax.plot(d["fecha"], d[y].rolling(ventana, min_periods=1).mean(), color=NEGRO, lw=1.8,
            label=f"Media móvil ({ventana} partidos)")
    ax.set_ylabel(etiqueta)
    ax.legend(frameon=False, ncol=3, fontsize=8, loc="upper left")
    return _png(fig)


def png_evolucion_equipo(df, y, etiqueta, ventana=5) -> bytes:
    d = df.sort_values("fecha").copy()
    d["fecha"] = pd.to_datetime(d["fecha"])
    fig, ax = _ejes()
    comp, otros = d[d["tipo"] == "Comparable"], d[d["tipo"] != "Comparable"]
    ax.scatter(comp["fecha"], comp[y], s=26, color=AMARILLO, edgecolor=NEGRO, lw=0.6, label="Comparable", zorder=3)
    ax.scatter(otros["fecha"], otros[y], s=26, color=GRIS, edgecolor=NEGRO, lw=0.6, label="No comparable", zorder=3)
    if len(comp):
        ax.plot(comp["fecha"], comp[y].rolling(ventana, min_periods=1).mean(), color=NEGRO, lw=1.8,
                label=f"Media móvil ({ventana} comparables)")
    ax.set_ylabel(etiqueta)
    ax.legend(frameon=False, ncol=3, fontsize=8, loc="upper left")
    return _png(fig)


def png_barras_simples(t, x, y, etiqueta, n_col=None, dec=0) -> bytes:
    fig, ax = _ejes(9, 2.8)
    etiquetas_x = [str(c) + "\n" + f"(n = {n})" for c, n in zip(t[x], t[n_col])] if n_col else list(t[x])
    barras = ax.bar(etiquetas_x, t[y], color=AMARILLO, edgecolor=NEGRO)
    for b, v in zip(barras, t[y]):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height(),
                f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", "."),
                ha="center", va="bottom", fontsize=8)
    ax.set_ylabel(etiqueta)
    ax.tick_params(axis="x", labelsize=8)
    return _png(fig)


def png_evolucion_cmj(cmj, y, etiqueta, media, bajo, alto) -> bytes:
    d = cmj.sort_values("fecha_hora")
    fig, ax = _ejes()
    ax.axhspan(bajo, alto, color=AMARILLO, alpha=0.25, lw=0, label="Rango habitual (media ± 1 DE)")
    ax.axhline(media, color=NEGRO, ls="--", lw=1)
    ax.plot(d["fecha_hora"], d[y], color=NEGRO, lw=1.2, marker="o", markersize=5,
            markerfacecolor=AMARILLO, markeredgecolor=NEGRO, zorder=3)
    ax.set_ylabel(etiqueta)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    return _png(fig)


def png_minutos_por_partido(df) -> bytes:
    d = df.sort_values("fecha").copy()
    d["fecha"] = pd.to_datetime(d["fecha"])
    fig, ax = _ejes(9, 2.8)
    colores = [COLOR_CONDICION.get(c, GRIS) for c in d["condicion"].fillna("Suplente")]
    ax.bar(d["fecha"], d["minutos"], width=2.5, color=colores, edgecolor=NEGRO, lw=0.4)
    ax.axhline(90, color=NEGRO, ls=":", lw=1)
    ax.set_ylabel("Minutos")
    ax.legend(handles=[matplotlib.patches.Patch(color=c, label=k) for k, c in COLOR_CONDICION.items()],
              frameon=False, fontsize=8, ncol=2, loc="upper left")
    return _png(fig)


def png_dispersion(df, x, y, etx, ety) -> bytes:
    d = df.dropna(subset=[x, y])
    fig, ax = _ejes()
    ax.scatter(d[x], d[y], s=30, color=AMARILLO, edgecolor=NEGRO, lw=0.7, zorder=3)
    if len(d) > 2:
        p = np.polyfit(d[x], d[y], 1)
        xs = np.linspace(d[x].min(), d[x].max(), 50)
        ax.plot(xs, np.polyval(p, xs), color=NEGRO, ls="--", lw=1.2, label="Tendencia")
        ax.legend(frameon=False, fontsize=8)
    ax.set_xlabel(etx)
    ax.set_ylabel(ety)
    return _png(fig)


def png_barras_vs_linea(perfil, x_titulo="Diferencia con la mediana de su línea (%)") -> bytes:
    d = perfil.dropna(subset=["diferencia_%"])
    fig, ax = _ejes(9, 2.8)
    ax.barh(d["metrica"], d["diferencia_%"], color=[AMARILLO if v >= 0 else GRIS for v in d["diferencia_%"]],
            edgecolor=NEGRO)
    ax.axvline(0, color=NEGRO, lw=1)
    for yy, v in enumerate(d["diferencia_%"]):
        ax.text(v, yy, f" {v:+.0f}% ", va="center", ha="left" if v >= 0 else "right", fontsize=8)
    ax.set_xlabel(x_titulo)
    ax.grid(False)
    return _png(fig)


def png_posicion_en_plantel(t, jugador, etiqueta) -> bytes:
    otros = t[t["codigo"] != jugador]
    propio = t[t["codigo"] == jugador]
    fig, ax = _ejes(9, 2.0)
    ax.scatter(otros["promedio"], np.random.default_rng(1).uniform(-0.25, 0.25, len(otros)), s=40,
               color=GRIS_CLARO, edgecolor=GRIS, lw=0.8, label="Plantel", zorder=2)
    ax.axvline(t["promedio"].median(), color=NEGRO, ls=":", lw=1, label="Mediana del plantel")
    if len(propio):
        ax.scatter(propio["promedio"], [0], s=260, marker="*", color=AMARILLO, edgecolor=NEGRO, lw=1, zorder=3)
        ax.annotate(f"{propio['promedio'].iloc[0]:.1f}".replace(".", ","), (propio["promedio"].iloc[0], 0), xytext=(0, -16),
                    textcoords="offset points", ha="center", fontsize=8)
    ax.set_yticks([])
    ax.set_ylim(-0.8, 0.8)
    ax.spines["left"].set_visible(False)
    ax.grid(False)
    ax.set_xlabel(etiqueta)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left")
    return _png(fig)


def png_radar(t, nombre_jugador, nombre_posicion) -> bytes:
    n = len(t)
    angulos = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist() + [0]
    valores = list(t["diferencia"]) + [t["diferencia"].iloc[0]]
    bajo, alto = _rango_radar(t["diferencia"])
    fig = plt.figure(figsize=(5.6, 4.4))
    ax = fig.add_subplot(polar=True)
    ax.plot(angulos, [0] * (n + 1), color=GRIS, ls="--", lw=1.2, label=f"Promedio {nombre_posicion} (0%)")
    ax.plot(angulos, valores, color=NEGRO, lw=1.8, label=nombre_jugador)
    ax.fill(angulos, valores, color=AMARILLO, alpha=0.45)
    etiquetas = [m + "\n" + f"{v:+.0f}%" for m, v in zip(t["metrica"], t["diferencia"])]
    ax.set_xticks(angulos[:-1], etiquetas, fontsize=7)
    ax.set_ylim(bajo, alto)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
    ax.tick_params(axis="y", labelsize=6)
    ax.legend(loc="upper right", bbox_to_anchor=(1.4, 1.12), fontsize=7, frameon=False)
    return _png(fig)

def png_barras_lineas(t, y, etiqueta) -> bytes:
    d = t.assign(linea=t["linea"].astype(str))
    lineas = [l for l in COLOR_LINEA if l in set(d["linea"])]
    temporadas = sorted(d["temporada"].unique())
    fig, ax = _ejes(9, 3)
    ancho = 0.8 / max(len(temporadas), 1)
    for i, temp in enumerate(temporadas):
        g = d[d["temporada"] == temp].set_index("linea").reindex(lineas)
        ax.bar(np.arange(len(lineas)) + i * ancho, g[y], width=ancho, label=str(temp),
               color=COLOR_TEMPORADA.get(str(temp), GRIS), edgecolor=NEGRO)
    ax.set_xticks(np.arange(len(lineas)) + ancho * (len(temporadas) - 1) / 2, lineas)
    ax.set_ylabel(etiqueta)
    ax.legend(frameon=False, fontsize=8)
    return _png(fig)


def png_cmj_por_evaluacion(t, y, etiqueta) -> bytes:
    d = t.copy()
    d["fecha"] = pd.to_datetime(d["fecha"])
    fig, ax = _ejes()
    ax.scatter(d["fecha"], d[y], s=d["jugadores"] * 6, color=AMARILLO, edgecolor=NEGRO, lw=0.7, zorder=3)
    ax.plot(d["fecha"], d[y].rolling(5, min_periods=1).mean(), color=NEGRO, lw=1.6, label="Media móvil (5)")
    ax.set_ylabel(etiqueta)
    ax.legend(frameon=False, fontsize=8)
    return _png(fig)
