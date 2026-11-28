"""
common/pdf_generator.py — Exportación a PDF con fpdf2 (como el ejemplo del curso).

Cada página arma una lista de "bloques" y esta función los convierte en un PDF:
    ("kpis",   {"Partidos": "97", ...})
    ("texto",  "Párrafo...")
    ("tabla",  DataFrame, "Título de la tabla")
    ("imagen", png_bytes, "Título del gráfico"[, ancho_mm])

Fuente: DejaVu Sans, que viene incluida con matplotlib. Las fuentes básicas de PDF
(Helvetica) no tienen caracteres como "≥" o "…"; DejaVu sí.
"""
from datetime import datetime
from pathlib import Path

import matplotlib
import pandas as pd
from fpdf import FPDF
from fpdf.fonts import FontFace

FUENTES = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
NEGRO, AMARILLO, GRIS_CLARO = (20, 20, 20), (255, 203, 4), (244, 244, 244)


def _celda(valor) -> str:
    """Texto de una celda: vacío -> '–'; números en formato español (9.487 / 18,4)."""
    if valor is None or (not isinstance(valor, str) and pd.isna(valor)):
        return "–"
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        # hasta 2 decimales, sin ceros de más (0,42 / 31,5 / 9.487); las tablas ya vienen redondeadas
        texto = f"{valor:,.2f}".rstrip("0").rstrip(".")
        return texto.replace(",", "X").replace(".", ",").replace("X", ".")
    return str(valor)


class ReportePDF(FPDF):
    def __init__(self, titulo: str, subtitulo: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.titulo, self.subtitulo = titulo, subtitulo
        self.add_font("DejaVu", "", str(FUENTES / "DejaVuSans.ttf"))
        self.add_font("DejaVu", "B", str(FUENTES / "DejaVuSans-Bold.ttf"))
        self.set_auto_page_break(auto=True, margin=16)
        self.set_margins(14, 14, 14)

    def header(self):
        self.set_fill_color(*NEGRO)
        self.rect(0, 0, 210, 24, "F")
        self.set_fill_color(*AMARILLO)
        self.rect(0, 0, 4, 24, "F")
        self.set_xy(12, 5)
        self.set_text_color(255, 255, 255)
        self.set_font("DejaVu", "B", 14)
        self.cell(0, 7, self.titulo)
        self.set_xy(12, 13)
        self.set_text_color(*AMARILLO)
        self.set_font("DejaVu", "", 9)
        self.cell(0, 5, self.subtitulo)
        self.set_text_color(*NEGRO)
        self.set_y(30)

    def footer(self):
        self.set_y(-11)
        self.set_font("DejaVu", "", 7.5)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5, f"GPS Peñarol · datos anonimizados · generado el "
                        f"{datetime.now():%d/%m/%Y %H:%M}", align="L")
        self.cell(0, 5, f"Página {self.page_no()}/{{nb}}", align="R")

    # --- bloques ---------------------------------------------------------
    def subtitulo_seccion(self, texto: str, espacio_minimo: float = 45):
        # Si queda poco lugar en la hoja, el título pasa a la siguiente con su contenido
        if self.get_y() > self.h - self.b_margin - espacio_minimo:
            self.add_page()
        self.ln(2)
        self.set_font("DejaVu", "B", 10.5)
        self.cell(0, 6, texto, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*AMARILLO)
        self.set_line_width(0.8)
        self.line(self.l_margin, self.get_y(), self.l_margin + 40, self.get_y())
        self.ln(2)

    def kpis(self, valores: dict):
        ancho = (self.epw - 3 * (len(valores) - 1)) / len(valores)
        y = self.get_y()
        for i, (nombre, valor) in enumerate(valores.items()):
            x = self.l_margin + i * (ancho + 3)
            self.set_fill_color(*GRIS_CLARO)
            self.rect(x, y, ancho, 15, "F")
            self.set_fill_color(*AMARILLO)
            self.rect(x, y, 1.5, 15, "F")
            self.set_xy(x + 3, y + 1.5)
            self.set_font("DejaVu", "", 7.5)
            self.cell(ancho - 4, 4, nombre)
            self.set_xy(x + 3, y + 6.5)
            self.set_font("DejaVu", "B", 12)
            self.cell(ancho - 4, 6, str(valor))
        self.set_y(y + 18)

    def texto(self, texto: str):
        self.set_font("DejaVu", "", 9)
        self.multi_cell(0, 4.6, texto, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def tabla(self, df: pd.DataFrame, titulo: str, max_filas: int = 60):
        self.subtitulo_seccion(titulo)
        # Cada celda a texto (vacíos -> "–"). Ojo: en pandas 3, astype(str) deja los NaN como NaN.
        d = df.head(max_filas).map(_celda)
        d.columns = [str(c) for c in d.columns]
        self.set_font("DejaVu", "", 7 if d.shape[1] > 8 else 8)
        self.set_fill_color(*GRIS_CLARO)          # color de las filas alternadas
        cabecera = FontFace(emphasis="BOLD", color=AMARILLO, fill_color=NEGRO)
        with self.table(headings_style=cabecera, line_height=4.6, text_align="CENTER",
                        cell_fill_color=GRIS_CLARO, cell_fill_mode="ROWS",
                        borders_layout="HORIZONTAL_LINES") as t:
            t.row(list(d.columns))
            for fila in d.itertuples(index=False):
                t.row(list(fila))
        if len(df) > max_filas:
            self.set_font("DejaVu", "", 7.5)
            self.cell(0, 5, f"(se muestran {max_filas} de {len(df)} filas; la tabla completa está en la app)",
                      new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def imagen(self, png: bytes, titulo: str, ancho_mm: float | None = None):
        """Imagen a todo el ancho, o centrada con el ancho indicado (ej. un radar, que es cuadrado)."""
        self.subtitulo_seccion(titulo)
        if ancho_mm:
            self.image(png, x=self.l_margin + (self.epw - ancho_mm) / 2, w=ancho_mm)
        else:
            self.image(png, w=self.epw)
        self.ln(2)


def generar_pdf(titulo: str, subtitulo: str, filtros: dict, bloques: list) -> bytes:
    pdf = ReportePDF(titulo, subtitulo)
    pdf.add_page()
    pdf.set_font("DejaVu", "", 8.5)
    pdf.multi_cell(0, 4.5, "Filtros: " + " · ".join(f"{k}: {v}" for k, v in filtros.items()),
                   new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    for bloque in bloques:
        tipo = bloque[0]
        if tipo == "kpis":
            pdf.kpis(bloque[1])
        elif tipo == "texto":
            pdf.texto(bloque[1])
        elif tipo == "tabla":
            pdf.tabla(bloque[1], bloque[2])
        elif tipo == "imagen":
            pdf.imagen(bloque[1], bloque[2], bloque[3] if len(bloque) > 3 else None)
    return bytes(pdf.output())
