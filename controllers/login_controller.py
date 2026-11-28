"""
controllers/login_controller.py — Login y control de sesión.

Cómo funciona:
  1. La contraseña NO está guardada en la base: se guarda su hash SHA-256.
     Al ingresar, se calcula el hash de lo que escribe el usuario y se compara.
  2. Si es correcto, el usuario queda en st.session_state ("memoria" de la sesión
     del navegador): al cambiar de página no hay que volver a loguearse.
  3. Todas las páginas llaman a requerir_login() al principio: si alguien entra
     directo por la URL de una página sin loguearse, ve el formulario y no los datos.
  4. Tras 3 intentos fallidos, el formulario se bloquea 30 segundos.
  5. ROLES: "staff" (admin) ve a todos los jugadores; "jugador" (usuario = su código J##)
     solo puede ver SUS datos: el jugador que se muestra sale de la sesión, no de la URL
     ni de un filtro que el usuario pueda cambiar.
"""
import hashlib
import hmac
import time

import streamlit as st

import models.sqlite as db
from controllers.menu_controller import MenuController

MAX_INTENTOS = 3
SEGUNDOS_BLOQUEO = 30


class LoginController:
    @staticmethod
    def hash_clave(clave: str) -> str:
        return hashlib.sha256(clave.encode("utf-8")).hexdigest()

    @staticmethod
    def validar_usuario(usuario: str, clave: str):
        """Devuelve un dict con los datos del usuario si las credenciales son válidas; si no, None."""
        filas = db.execute_query(
            "SELECT id, usuario, nombre, rol, jugador, clave_hash FROM usuarios "
            "WHERE usuario = ? COLLATE NOCASE AND activo = 1", (usuario.strip(),))
        if not filas:
            return None
        id_, usuario_db, nombre, rol, jugador, clave_hash = filas[0]
        # compare_digest compara en tiempo constante (buena práctica de seguridad)
        if hmac.compare_digest(LoginController.hash_clave(clave), clave_hash):
            return {"id": id_, "usuario": usuario_db, "nombre": nombre, "rol": rol, "jugador": jugador}
        return None

    @staticmethod
    def _segundos_bloqueado() -> int:
        hasta = st.session_state.get("bloqueado_hasta", 0)
        return max(0, int(hasta - time.time()))

    @staticmethod
    def _formulario():
        _, centro, _ = st.columns([1, 1.3, 1])
        with centro:
            st.markdown('<div class="franja"><h1>Mi perfil condicional</h1>'
                        '<p>Peñarol · partidos (GPS) y saltabilidad (CMJ) · acceso restringido</p></div>',
                        unsafe_allow_html=True)
            bloqueo = LoginController._segundos_bloqueado()
            if bloqueo:
                st.error(f"Demasiados intentos fallidos. Probá de nuevo en {bloqueo} segundos.")
            with st.form("frm_login"):
                usuario = st.text_input("Usuario", placeholder="Ingresá tu usuario")
                clave = st.text_input("Contraseña", type="password", placeholder="Ingresá tu contraseña")
                ingresar = st.form_submit_button("Ingresar", type="primary", width="stretch",
                                                 disabled=bool(bloqueo))
            if ingresar:
                LoginController._procesar(usuario, clave)
            st.caption("Jugadores: tu usuario es tu código (ej. J09) y la clave que te dio el staff. "
                       "Staff: admin. Datos anonimizados.")

    @staticmethod
    def _procesar(usuario: str, clave: str):
        if not usuario or not clave:
            st.warning("Completá usuario y contraseña.")
            return
        datos = LoginController.validar_usuario(usuario, clave)
        if datos:
            st.session_state["usuario"] = datos["usuario"]
            st.session_state["nombre"] = datos["nombre"]
            st.session_state["rol"] = datos["rol"]
            st.session_state["jugador_propio"] = datos["jugador"]
            st.session_state["inicio_sesion"] = time.strftime("%d/%m/%Y %H:%M")
            st.session_state["intentos"] = 0
            st.rerun()
        intentos = st.session_state.get("intentos", 0) + 1
        st.session_state["intentos"] = intentos
        if intentos >= MAX_INTENTOS:
            st.session_state["bloqueado_hasta"] = time.time() + SEGUNDOS_BLOQUEO
            st.session_state["intentos"] = 0
            st.rerun()
        st.error(f"Usuario o contraseña incorrectos ({intentos}/{MAX_INTENTOS} intentos).")

    @staticmethod
    def requerir_login():
        """Si hay sesión, dibuja el menú y deja seguir; si no, muestra el login y frena la página."""
        if "usuario" in st.session_state:
            MenuController.generar_menu()
            return
        LoginController._formulario()
        st.stop()

    @staticmethod
    def es_staff() -> bool:
        return st.session_state.get("rol") == "staff"

    @staticmethod
    def jugador_actual() -> str:
        """Código del jugador a mostrar: el propio (rol jugador) o el elegido en el menú (staff)."""
        if LoginController.es_staff():
            return st.session_state.get("jugador_sel")
        return st.session_state.get("jugador_propio")

    @staticmethod
    def cerrar_sesion():
        st.session_state.clear()
        st.switch_page("home.py")
