"""Abre TODAS las páginas del dashboard con AppTest y revisa que no haya excepciones ni errores en pantalla.

Uso: python backend/probar_frontend.py
Escenarios: servicio real con la base semilla (última semana 2026-08-31), la misma base después de cargar la semana
2026-09-07 desde la página «Datos y carga», y el servicio de ejemplo. No toca la base de trabajo.
"""
import os
import sys
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "frontend")]
_TMP = tempfile.mkdtemp(prefix="bg_frontend_")
os.environ["BG_DB"] = str(Path(_TMP) / "prueba.db")
os.environ.pop("DATABASE_URL", None)
os.environ.pop("BG_SERVICIO", None)

from streamlit.testing.v1 import AppTest  # noqa: E402
from streamlit.util import calc_hash  # noqa: E402

PAGINAS = ["Inicio", "Mapa y alertas", "Qué hacer", "Indicadores", "Confianza del modelo", "Datos y carga", "Ayuda",
           "Detalle técnico"]
RUTAS = dict(zip(PAGINAS, ["inicio", "mapa-alertas", "que-hacer", "indicadores", "confianza", "datos", "ayuda", "detalle-tecnico"]))
SECCIONES = ["Indicadores", "Proyección", "Riesgo de fuego", "Contexto", "Control del modelo"]
fallas = []


def chequeo(nombre, cond, detalle=""):
    print(("OK    " if cond else "FALLA ") + nombre + (f"  {detalle}" if detalle else ""))
    if not cond:
        fallas.append(nombre)


def nueva():
    at = AppTest.from_file(str(RAIZ / "frontend" / "app.py"), default_timeout=600)
    at.run()
    return at


def ir(at, titulo):
    """Deja el AppTest en la página: así las siguientes interacciones se quedan en ella."""
    at._page_hash = "" if titulo == "Inicio" else calc_hash(RUTAS[titulo])
    at.run()
    return at


def texto(at):
    return " ".join(str(x.value) for tipo in ("markdown", "header", "subheader", "caption") for x in getattr(at, tipo))


def limpio(at):
    return not at.exception and not at.error


def errores(at):
    return "" if limpio(at) else str([str(e.value)[:200] for e in list(at.exception) + list(at.error)])


# marca que solo aparece en cada página
MARCA = {"Inicio": "Los dos pronósticos", "Mapa y alertas": "Mapa y alertas", "Qué hacer": "Plan por estado",
         "Indicadores": "De dónde salen los umbrales", "Confianza del modelo": "Qué tan grave es el riesgo",
         "Datos y carga": "Datos y carga", "Ayuda": "¿Qué son los dos pronósticos?", "Detalle técnico": "Detalle técnico"}


def recorrer(escenario):
    for pagina in PAGINAS:
        at = ir(nueva(), pagina)
        chequeo(f"[{escenario}] {pagina}", limpio(at) and MARCA[pagina] in texto(at), errores(at))
    at = ir(nueva(), "Mapa y alertas")
    for modo in at.radio(key="mapa_modo").options:
        at.radio(key="mapa_modo").set_value(modo).run()
        chequeo(f"[{escenario}] mapa coloreado por {modo}", limpio(at), errores(at))
    at = ir(nueva(), "Detalle técnico")
    for seccion in SECCIONES:
        at.radio(key="c2_dt_seccion").set_value(seccion).run()
        chequeo(f"[{escenario}] Detalle técnico: {seccion}", limpio(at), errores(at))


from backend import servicio as S  # noqa: E402

print("== 1. Base semilla ==")
S._asegurar_base()
chequeo("última semana de la semilla", S.ultima_semana() == "2026-08-31", S.ultima_semana())
recorrer("2026-08-31")

print("== 2. Cargar la semana 2026-09-07 desde la pantalla y usar los dos botones ==")
at = ir(nueva(), "Datos y carga")
at.button(key="c2_simular").click().run()
chequeo("la carga termina sin errores y avanza la semana", not at.exception and S.ultima_semana() == "2026-09-07", S.ultima_semana())
chequeo("aparecen los botones «Ver alertas» y «Qué hacer»",
        {"c2_ver_alertas", "c2_que_hacer"} <= {b.key for b in at.button}, errores(at))
at.button(key="c2_ver_alertas").click().run()
chequeo("«Ver alertas» abre Mapa y alertas", limpio(at) and any(r.key == "mapa_modo" for r in at.radio), errores(at))
chequeo("y queda en la semana cargada", at.session_state["semana_sel"] == "2026-09-07")
at = ir(nueva(), "Datos y carga")
at.session_state["c2_resultado"] = dict(ok=True, semana="2026-09-07", mensaje="Cargada.", n_alertas=0, tipo="carga")
at.run()
at.button(key="c2_que_hacer").click().run()
chequeo("«Qué hacer» abre la página Qué hacer", limpio(at) and "Plan por estado" in texto(at), errores(at))

print("== 3. Con la semana 2026-09-07 cargada ==")
recorrer("2026-09-07")

print("== 4. Servicio de ejemplo ==")
os.environ["BG_SERVICIO"] = "stub"
import streamlit as st  # noqa: E402

st.cache_resource.clear()
st.cache_data.clear()
recorrer("ejemplo")

print("\nRESULTADO:", "TODO OK" if not fallas else f"FALLAS: {fallas}")
sys.exit(1 if fallas else 0)
