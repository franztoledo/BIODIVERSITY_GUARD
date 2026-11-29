"""Abre TODAS las páginas del dashboard con AppTest y revisa que no haya excepciones ni errores en pantalla.

Uso: python backend/probar_frontend.py
Escenarios: servicio real con la base semilla (última semana 2026-08-31), la misma base después de cargar la semana
2026-09-07 desde la página «Datos y carga», y el servicio de ejemplo. No toca la base de trabajo.
En cada uno revisa los carteles «Qué estoy viendo», las leyendas y los tres perfiles; además la plantilla de carga.
"""
import io
import os
import re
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

import pandas as pd  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
from streamlit.util import calc_hash  # noqa: E402

import perfiles as PF  # noqa: E402

PAGINAS = [p[1] for p in PF.PAGINAS.values()]
RUTAS = {p[1]: p[3] for p in PF.PAGINAS.values()}
# carteles «Qué estoy viendo» y leyendas que cada página debe mostrar al abrirse
CARTELES = {"Inicio": ["inicio", "atender_primero"], "Mapa y alertas": ["mapa_alertas"],
            "Qué hacer": ["que_hacer", "plan_por_estado", "senales_contexto"],
            "Indicadores": ["indicadores", "senales_contexto"], "Confianza del modelo": ["confianza"],
            "Por qué el modelo es aceptable": ["modelo_aceptable"], "Detalle técnico": ["dt_indicadores"],
            "Datos y carga": ["datos_carga"], "Ayuda": ["ayuda"], "Resumen semanal y mensual": ["resumen"],
            "Buscar municipio": ["buscar_municipio"], "Reportar un incidente": ["incidentes"]}
LEYENDAS = {"Inicio": ["alertas_municipio"], "Mapa y alertas": ["alertas_municipio"], "Qué hacer": ["plan_estado"],
            "Indicadores": ["indicadores"], "Confianza del modelo": ["confianza"], "Datos y carga": ["carga"],
            "Resumen semanal y mensual": ["resumen"], "Buscar municipio": ["alertas_municipio", "riesgo_f2"],
            "Reportar un incidente": ["incidentes"]}
SECCIONES = ["Indicadores", "Proyección", "Riesgo de fuego", "Contexto", "Control del modelo"]
fallas = []


def chequeo(nombre, cond, detalle=""):
    print(("OK    " if cond else "FALLA ") + nombre + (f"  {detalle}" if detalle else ""))
    if not cond:
        fallas.append(nombre)


def nueva(perfil=None):
    at = AppTest.from_file(str(RAIZ / "frontend" / "app.py"), default_timeout=600)
    if perfil:
        at.session_state["perfil_sel"] = perfil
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


def carteles(at):
    return re.findall(r"data-queveo='(\w+)'", texto(at))


def leyendas(at):
    return re.findall(r"data-leyenda='(\w+)'", texto(at))


def enlaces(at):
    """Títulos del menú dibujado en la barra lateral."""
    return [e.proto.label for e in at.sidebar.get("page_link")]


# marca que solo aparece en cada página
MARCA = {"Inicio": "Los dos pronósticos", "Mapa y alertas": "Mapa y alertas", "Qué hacer": "Plan por estado",
         "Indicadores": "De dónde salen los umbrales", "Confianza del modelo": "Qué tan grave es el riesgo",
         "Datos y carga": "Datos y carga", "Ayuda": "¿Qué son los dos pronósticos?", "Detalle técnico": "Detalle técnico",
         "Por qué el modelo es aceptable": "Por qué estos valores son aceptables",
         "Resumen semanal y mensual": "Cuadro por periodo", "Buscar municipio": "Buscar municipio",
         "Reportar un incidente": "Es una demostración"}


def recorrer(escenario):
    for pagina in PAGINAS:
        at = ir(nueva(), pagina)
        chequeo(f"[{escenario}] {pagina}", limpio(at) and MARCA[pagina] in texto(at), errores(at))
        chequeo(f"[{escenario}] {pagina}: carteles", set(CARTELES[pagina]) <= set(carteles(at)), str(carteles(at)))
        if pagina in LEYENDAS:
            vistas = leyendas(at)
            chequeo(f"[{escenario}] {pagina}: leyendas sin duplicar",
                    set(LEYENDAS[pagina]) <= set(vistas) and (pagina == "Indicadores" or len(vistas) == len(set(vistas))),
                    str(vistas))
    at = ir(nueva(), "Mapa y alertas")
    esperado = [("mapa_alertas", "alertas_municipio"), ("mapa_focos_f1", "focos_f1"), ("mapa_riesgo_f2", "riesgo_f2")]
    for modo, (cartel, ley) in zip(at.radio(key="mapa_modo").options, esperado):
        at.radio(key="mapa_modo").set_value(modo).run()
        chequeo(f"[{escenario}] mapa «{modo}»: su cartel y su leyenda",
                limpio(at) and carteles(at) == [cartel] and leyendas(at) == [ley], f"{carteles(at)} {leyendas(at)} {errores(at)}")
    chequeo(f"[{escenario}] sin estado elegido no hay resumen de zona", "Resumen de la zona" not in texto(at))
    at.selectbox(key="mapa_uf").set_value("PA").run()
    chequeo(f"[{escenario}] con estado elegido aparece «Resumen de la zona: Pará»",
            limpio(at) and "Resumen de la zona: Pará" in texto(at), errores(at))
    at = ir(nueva(), "Detalle técnico")
    for seccion, cartel in zip(SECCIONES, ["dt_indicadores", "dt_proyeccion", "dt_riesgo", "dt_contexto", "dt_control"]):
        at.radio(key="c2_dt_seccion").set_value(seccion).run()
        chequeo(f"[{escenario}] Detalle técnico: {seccion}",
                limpio(at) and carteles(at) == [cartel] and (seccion != "Riesgo de fuego" or "riesgo_f2" in leyendas(at)),
                errores(at))
    for perfil in PF.PERFILES:
        titulos = PF.titulos(perfil)
        at = nueva(perfil)
        chequeo(f"[{escenario}] perfil {perfil}: menú", limpio(at) and enlaces(at) == titulos, str(enlaces(at)))
        for pagina in titulos:
            at = ir(nueva(perfil), pagina)
            chequeo(f"[{escenario}] perfil {perfil}: {pagina}",
                    limpio(at) and MARCA[pagina] in texto(at) and enlaces(at) == titulos, errores(at))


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

print("== 5. Cambio de perfil ==")
os.environ.pop("BG_SERVICIO", None)
st.cache_resource.clear()
st.cache_data.clear()
at = nueva()
chequeo("el perfil por defecto es Operativo", at.selectbox(key="perfil_sel").value == "Operativo")
at.selectbox(key="semana_sel").set_value("2026-08-31").run()
at.selectbox(key="perfil_sel").set_value("Técnico").run()
chequeo("al pasar a Técnico se abre «Confianza del modelo»", limpio(at) and "confianza" in carteles(at), errores(at))
chequeo("y se conserva la semana elegida", at.session_state["semana_sel"] == "2026-08-31", at.session_state["semana_sel"])
at = nueva()
at.selectbox(key="perfil_sel").set_value("Gestión").run()
chequeo("al pasar a Gestión se abre Inicio con su menú",
        limpio(at) and "inicio" in carteles(at) and enlaces(at) == PF.titulos("Gestión"), errores(at))

print("== 6. Plantilla de carga y nombres de estado ==")
from backend.base_datos import COLUMNAS_PANEL  # noqa: E402

nombre, contenido = S.plantilla_csv()
t = pd.read_csv(io.BytesIO(contenido))
chequeo("columnas de la plantilla = las que exige el validador", list(t.columns) == COLUMNAS_PANEL)
chequeo("la plantilla trae 3 filas de ejemplo", len(t) == 3, f"({len(t)})")
chequeo("la guía describe las mismas columnas", [c["columna"] for c in S.especificacion_columnas()] == COLUMNAS_PANEL)
for caso, datos in [("vacía (solo columnas)", contenido.split(b"\n")[0] + b"\n"), ("sin llenar (3 filas)", contenido)]:
    v = S.validar_semana(datos, nombre)
    chequeo(f"plantilla {caso}: rechazada con mensaje", not v["ok"] and v["mensajes"][0].startswith("ERROR: "), v["mensajes"][0])
nombre, contenido = S.semana_ejemplo()
v = S.validar_semana(contenido, nombre)
chequeo("la semana de ejemplo completa pasa la revisión", v["ok"], f"{nombre} {v['mensajes'][-1]}")
textos_ctx = " ".join(k["lectura"] for s in S.semanas_disponibles() for k in S.resumen_kpis(s)
                      if k["id"] in ("variacion_interanual", "riesgo_fuego_inpe", "calidad_aire_pm25"))
siglas = re.findall(r"\b(AC|AM|AP|MA|MT|PA|RO|RR|TO)\b", textos_ctx)
chequeo("los textos de contexto nombran los estados sin siglas", not siglas, str(sorted(set(siglas))))

print("== 7. Sin emojis ==")
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2139\u203c\u2049\u20e3\u2194-\u21aa\u2300-\u23ff\u25a0-\u25ff"
                   "\u2600-\u27bf\u2b00-\u2bff\ufe0f]")
con_emoji = [p.name for p in (RAIZ / "frontend").rglob("*.py") if EMOJI.search(p.read_text(encoding="utf-8"))]
chequeo("cero emojis en frontend/", not con_emoji, str(con_emoji))

print("\nRESULTADO:", "TODO OK" if not fallas else f"FALLAS: {fallas}")
sys.exit(1 if fallas else 0)
