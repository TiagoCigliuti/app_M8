"""
common/exportar.py — Botones "Imprimir" y "Exportar PDF" de cada página.

- Imprimir: un botón HTML que llama a window.print() (el navegador abre su diálogo
  de impresión, donde también se puede elegir "Guardar como PDF"). Se inserta con
  st.html (sin iframe) y unsafe_allow_javascript=True: es seguro porque el HTML es
  fijo, escrito por nosotros, y no incluye nada que ingrese un usuario.
  El CSS de common/estilos.py oculta al imprimir el menú lateral y los botones.
- Exportar PDF: genera un informe propio con fpdf2 (tablas + gráficos) y lo ofrece
  con st.download_button.
"""
import streamlit as st

# Streamlit elimina los atributos onclick del HTML por seguridad, así que el clic se
# escucha con un <script> (una sola vez por pestaña, "delegado" en el documento:
# funciona aunque Streamlit vuelva a dibujar el botón).
BOTON_IMPRIMIR = """
<button class="no-imprimir btn-imprimir" style="width:100%; height:40px; cursor:pointer;
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; background:#FFFFFF; color:#141414;
  border:1px solid #BDBDBD; border-radius:6px; font-size:15px; font-family:inherit;">
  🖨️ Imprimir</button>
<script>
  if (!window.__botonImprimir) {
    window.__botonImprimir = true;
    document.addEventListener("click", (e) => {
      if (e.target.closest(".btn-imprimir")) { window.print(); }
    });
  }
</script>
"""


def barra_exportar(pdf_bytes: bytes, nombre_archivo: str):
    """Dibuja los dos botones uno al lado del otro."""
    c1, c2, _ = st.columns([1, 1, 2])
    with c1:
        st.html(BOTON_IMPRIMIR, unsafe_allow_javascript=True)
    with c2:
        st.download_button("📄 Exportar PDF", data=pdf_bytes, file_name=nombre_archivo,
                           mime="application/pdf", width="stretch", type="primary")
