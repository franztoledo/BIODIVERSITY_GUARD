"""Páginas del dashboard y utilidades comunes a todas.

Convención para cada módulo de página (la usa app.py):

    def mostrar(sv, semana: str) -> None
    def render(sv) -> None        # alternativa: lee la semana de st.session_state[CLAVE_SEMANA]

`sv` es el servicio (real o de ejemplo) y `semana` la semana elegida en la barra lateral.
Un módulo que aún no existe se muestra como "en construcción".

Cuando entra una semana nueva, app.py la selecciona sola en la siguiente ejecución; `ir_a_semana(semana)` lo fuerza.
Para abrir otra página: st.session_state[CLAVE_PAGINA] = "<título de la página>".
"""
import pandas as pd
import streamlit as st

import perfiles as PF

# Claves de st.session_state
CLAVE_SEMANA = "semana_sel"        # semana elegida (la usa el selector de la barra lateral)
CLAVE_PENDIENTE = "semana_nueva"   # semana a la que hay que saltar en la siguiente ejecución
CLAVE_PAGINA = "pagina"            # título de la página que hay que abrir en la siguiente ejecución
CLAVE_PERFIL = "perfil_sel"        # perfil elegido en «Ver como»


def ir_a_semana(semana: str):
    """Deja la app posicionada en `semana` y vuelve a ejecutarla.

    No se puede escribir directamente en CLAVE_SEMANA porque el selector ya está dibujado.
    """
    st.session_state[CLAVE_PENDIENTE] = semana
    st.cache_data.clear()
    st.rerun()


def en_menu(titulo: str) -> bool:
    """True si el perfil elegido tiene esa página en su menú: los botones hacia otras páginas no se muestran."""
    return titulo in PF.titulos(st.session_state.get(CLAVE_PERFIL, PF.PERFIL_DEFECTO))


def version_datos(info: dict) -> str:
    """Cambia cuando entra o se reemplaza una semana: sirve para invalidar la caché."""
    ing = info.get("ultima_ingesta") or {}
    return f"{info.get('motor')}|{info.get('ultima_semana')}|{ing.get('fecha')}"


def fichas(sv) -> dict:
    """Fichas de los indicadores por id (docs/fichas_kpi.json, a través del servicio)."""
    return {f["id"]: f for f in sv.fichas()}


# El prefijo "_" en _sv evita que Streamlit intente calcular el hash del módulo del servicio.
@st.cache_data(show_spinner=False)
def resumen_de_semana(_sv, nombre, semana, version) -> dict:  # no llamarla «resumen»: así se llama una página
    return _sv.resumen_ejecutivo(semana)


@st.cache_data(show_spinner="Preparando la lista de municipios...")
def municipios(_sv, nombre, semana, version) -> pd.DataFrame:
    """Un municipio por fila: posición en el mapa, nivel en palabras, acción, por qué y si está en alerta.

    No calcula niveles ni alertas: junta lo que ya devuelve el servicio.
    """
    pred = _sv.predicciones(semana)
    if pred.empty:
        return pd.DataFrame()
    base = _sv.tabla_alertas(semana).merge(pred[["municipio_norm", "uf", "lat", "lon"]], on=["municipio_norm", "uf"], how="left")
    top = _sv.top_prioridades(semana, len(base))
    # El nombre "bonito" del servicio solo cambia mayúsculas respecto de municipio_norm.
    top = top.assign(_clave=top["municipio"].str.casefold())
    base = base.assign(_clave=base["municipio_norm"].str.casefold())
    d = base.merge(top[["_clave", "uf", "municipio", "nivel", "accion", "por_que"]], on=["_clave", "uf"], how="left")
    d["municipio"] = d["municipio"].fillna(d["municipio_norm"].str.title())
    # El servicio de ejemplo solo trae detalle de los primeros de la lista.
    d["nivel"] = d["nivel"].fillna("Sin dato")
    d["accion"] = d["accion"].fillna("Sin dato")
    d["por_que"] = d["por_que"].fillna("Sin dato")
    d["es_alerta"] = d["es_alerta"].astype(bool)
    return d.drop(columns="_clave").sort_values("prioridad").reset_index(drop=True)
