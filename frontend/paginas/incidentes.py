"""Reportar un incidente («levantar la mano», perfil Operativo).

Los avisos se guardan en la base. No envían nada a nadie y no cambian alertas, indicadores ni pronósticos.
Todo texto escrito por una persona se escapa antes de ponerlo en HTML.
"""
import logging
from html import escape

import pandas as pd
import streamlit as st

import estilos as E
import paginas as P
import textos_t2 as T2

X = T2.IC
ESTADO_CHIP = {"abierto": "ambar", "atendido": "verde"}


def fecha_hora(texto) -> str:
    """'2026-11-29 15:04:05' -> '29/11/2026 15:04'."""
    t = str(texto or "")
    return f"{t[8:10]}/{t[5:7]}/{t[:4]} {t[11:16]}" if len(t) >= 16 else "Sin dato"


def fila_incidente(r) -> list[str]:
    """Celdas HTML (ya escapadas) de un incidente."""
    semana = str(r.semana_referencia or "")
    return [E.chip(ESTADO_CHIP.get(r.estado, "sin_dato"), X.get(r.estado, r.estado)), fecha_hora(r.creado_en),
            f"{escape(r.municipio)} ({escape(r.uf)})", escape(r.tipo), escape(r.nota or X["sin_nota"]),
            f"{semana[8:10]}/{semana[5:7]}/{semana[:4]}" if semana else "Sin dato"]


def opciones_municipio(municipios: pd.DataFrame) -> dict:
    """{etiqueta: (municipio_norm, uf)} con los municipios en alerta primero (en orden de prioridad) y el resto por nombre."""
    alerta = municipios[municipios["es_alerta"]].sort_values("prioridad")
    resto = municipios[~municipios["es_alerta"]].sort_values(["municipio", "uf"])
    opciones = {f"{r.municipio} ({r.uf}), {X['en_alerta']}": (r.municipio_norm, r.uf) for r in alerta.itertuples()}
    opciones.update({f"{r.municipio} ({r.uf})": (r.municipio_norm, r.uf) for r in resto.itertuples()})
    return opciones


def _formulario(sv, semana):
    municipios = P.municipios(sv, sv.__name__, semana, st.session_state.get("version_datos", ""))
    if municipios.empty:
        st.info(X["error"])
        return
    opciones = opciones_municipio(municipios)
    vuelta = st.session_state.get("ic_vuelta", 0)  # al guardar cambia y el formulario queda limpio
    st.subheader(X["formulario"])
    with st.form(f"ic_form_{vuelta}"):
        municipio = st.selectbox(X["municipio"], list(opciones), key=f"ic_municipio_{vuelta}")
        tipo = st.selectbox(X["tipo"], sv.tipos_incidente(), key=f"ic_tipo_{vuelta}")
        nota = st.text_area(X["nota"], max_chars=sv.MAX_NOTA, key=f"ic_nota_{vuelta}")
        enviar = st.form_submit_button(X["boton"], type="primary")
    if enviar:
        norm, uf = opciones[municipio]
        r = sv.registrar_incidente(norm, uf, tipo, nota, semana_referencia=semana)
        if r["ok"]:
            st.session_state["ic_vuelta"] = vuelta + 1
            st.session_state["ic_enviado"] = True
            st.cache_data.clear()
            st.rerun()
        st.error(r["mensaje"])


def _abiertos(sv):
    total = sv.contar_incidentes_abiertos()
    st.subheader(X["abiertos"])
    d = sv.listar_incidentes("abierto", limite=T2.ABIERTOS_VISIBLES)
    if d.empty:
        st.info(X["sin_abiertos"])
        return
    if total > len(d):
        st.caption(X["recortada"].format(n=len(d), total=total))
    for r in d.itertuples():
        texto, boton = st.columns([5, 1], vertical_alignment="center")
        with texto:
            E.tabla_html(X["columnas"], [fila_incidente(r)], compacta=True)
        if boton.button(X["atender"], key=f"ic_atender_{r.id}"):
            sv.marcar_atendido(r.id)
            st.cache_data.clear()
            st.rerun()


def _atendidos(sv):
    d = sv.listar_incidentes("atendido", limite=T2.ATENDIDOS_VISIBLES)
    with st.expander(X["atendidos"].format(n=T2.ATENDIDOS_VISIBLES)):
        if d.empty:
            st.write(X["sin_atendidos"])
            return
        E.tabla_html(X["columnas"] + [X["col_atendido"]], [fila_incidente(r) + [fecha_hora(r.atendido_en)] for r in d.itertuples()],
                     compacta=True)


def mostrar(sv, semana):
    st.header(X["titulo"])
    E.que_veo("incidentes")
    E.banner("sin_dato", X["aviso"])
    if not getattr(sv, "tipos_incidente", lambda: [])():
        E.leyenda("incidentes")
        st.info(X["no_disponible"])
        return
    try:
        if st.session_state.pop("ic_enviado", False):
            st.success(X["enviado"])
        _formulario(sv, semana)
        E.leyenda("incidentes")
        _abiertos(sv)
        _atendidos(sv)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Incidentes: %s", e)
        st.error(X["error"])
