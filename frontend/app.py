"""BIODIVERSITY-GUARD-Predict: armado del dashboard (navegación y barra lateral).

Cada página vive en frontend/paginas/. Solo se usa lo que devuelve conexion.obtener_servicio(); no se leen CSV ni modelos.
"""
import importlib
import importlib.util
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estilos as E  # noqa: E402
import paginas as P  # noqa: E402
from conexion import obtener_servicio  # noqa: E402

st.set_page_config(page_title="BIODIVERSITY-GUARD-Predict", page_icon="🌳", layout="wide")

# (módulo en frontend/paginas, título, ícono, dirección en la URL)
PAGINAS = [("inicio", "Inicio", "🏠", "inicio"),
           ("mapa_alertas", "Mapa y alertas", "🗺️", "mapa-alertas"),
           ("que_hacer", "Qué hacer", "✅", "que-hacer"),
           ("confianza", "Confianza del modelo", "🎯", "confianza"),
           ("datos", "Datos y carga", "📤", "datos"),
           ("ayuda", "Ayuda", "❓", "ayuda")]
PAGINAS_TECNICAS = [("detalle_tecnico", "Detalle técnico", "🔧", "detalle-tecnico")]


@st.cache_resource(show_spinner="Preparando la base de datos...")
def _iniciar():
    sv, aviso = obtener_servicio()
    sv.semanas_disponibles()  # la primera llamada crea o precarga la base si hace falta
    return sv, aviso


SV, AVISO_SERVICIO = _iniciar()


def _pagina(modulo, titulo, icono, ruta):
    """Crea la página. Si su módulo todavía no existe, muestra un aviso en lugar de fallar."""
    def dibujar():
        if importlib.util.find_spec(f"paginas.{modulo}") is None:
            st.markdown(f"<div class='bg-titular'>{titulo}</div>", unsafe_allow_html=True)
            E.banner("sin_dato", "Esta página todavía no está disponible.", "En construcción")
            return
        importlib.import_module(f"paginas.{modulo}").mostrar(SV, st.session_state[P.CLAVE_SEMANA])

    return st.Page(dibujar, title=titulo, icon=icono, url_path=ruta, default=modulo == "inicio")


E.aplicar()
nav = st.navigation({"": [_pagina(*p) for p in PAGINAS],
                     "Para el equipo técnico": [_pagina(*p) for p in PAGINAS_TECNICAS]}, expanded=True)

# ------------------------------------------------------------ semana elegida
semanas = SV.semanas_disponibles()
ultima = semanas[-1]
pendiente = st.session_state.pop(P.CLAVE_PENDIENTE, None)
if pendiente in semanas:                                      # una página pidió ir a una semana
    st.session_state[P.CLAVE_SEMANA] = pendiente
elif st.session_state.get("ultima_vista", ultima) != ultima:  # entró una semana nueva
    st.session_state[P.CLAVE_SEMANA] = ultima
elif st.session_state.get(P.CLAVE_SEMANA) not in semanas:     # primera visita
    st.session_state[P.CLAVE_SEMANA] = ultima
else:
    st.session_state[P.CLAVE_SEMANA] = st.session_state[P.CLAVE_SEMANA]  # conserva la elección al cambiar de página
st.session_state["ultima_vista"] = ultima

# ------------------------------------------------------------ barra lateral
info = SV.info_base()
st.session_state["version_datos"] = f"{P.version_datos(info)}|{ultima}"

with st.sidebar:
    st.markdown("### 🌳 BIODIVERSITY-GUARD")
    st.markdown(f"**{E.semana_simple(st.session_state[P.CLAVE_SEMANA])}**")
    st.selectbox("Cambiar de semana", semanas[::-1], key=P.CLAVE_SEMANA,
                 format_func=lambda s: f"Desde el {s[8:10]}/{s[5:7]}/{s[:4]}")
    st.divider()
    registros = f"{sum((info.get('registros') or {}).values()):,}".replace(",", " ")
    carga = info.get("ultima_ingesta") or {}
    linea = f"🗄️ Base de datos: {info.get('motor', 'sin dato')}, {registros} registros."
    if carga.get("fecha"):
        linea += f" Última carga: {E.fecha_simple(carga['fecha'])}"
        linea += "." if carga.get("estado") == "aceptada" else f" ({carga.get('estado')})."
    st.caption(linea)
    st.caption(f"Versión del modelo: {info.get('version_modelo', 'sin dato')}")

if AVISO_SERVICIO:
    st.warning(AVISO_SERVICIO)
if "stub" in SV.__name__:
    st.warning("Servicio de ejemplo: las cifras son de muestra y no sirven para decidir.")

nav.run()
