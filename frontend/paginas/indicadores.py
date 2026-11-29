"""Página «Indicadores»: los 7 indicadores de resultado y contexto y el cuadro «De dónde salen los umbrales».

Los valores y estados vienen de resumen_kpis(semana); los rangos, el motivo, la fuente, el límite conocido y la acción vienen
de las fichas (docs/fichas_kpi.json). Aquí no se escribe ningún umbral: solo se da formato.
"""
import logging
import re
from html import escape

import streamlit as st

import estilos as E
import paginas as P
import textos as T

# Textos de la ficha que significan "esta parte no aporta al umbral"
_NO_APORTA = ("No se ", "Sin umbral")
_DISENO = "anticipacion_alerta"


def primera_frase(texto: str) -> str:
    return re.split(r"(?<=\.)\s+(?=[A-ZÁÉÍÓÚ¿])", str(texto).strip())[0]


def _base(ficha):
    """(dato pasado, experiencia del negocio) o None si la ficha no los trae completos."""
    b = ficha.get("base_del_umbral") or {}
    dato, negocio = str(b.get("dato pasado") or "").strip(), str(b.get("experiencia del negocio") or "").strip()
    return (dato, negocio) if dato and negocio else None


def _aporta(texto):
    return not texto.startswith(_NO_APORTA)


def origen(ficha) -> str:
    base = _base(ficha)
    if base is None:
        return T.IN["sin_origen"]
    if ficha["id"] == _DISENO:
        return "Decisión de diseño"
    dato, negocio = (_aporta(x) for x in base)
    if dato and negocio:
        return "Mixto"
    return "Dato histórico" if dato else "Criterio del negocio / norma" if negocio else T.IN["sin_origen"]


def como_se_obtuvo(ficha) -> str:
    """Una o dos frases: la primera de cada parte de base_del_umbral que sí aporta."""
    base = _base(ficha)
    if base is None:
        return T.IN["sin_origen"]
    return " ".join(primera_frase(x) for x in base if _aporta(x)) or T.IN["sin_origen"]


def por_que_limite(ficha) -> str:
    """Una frase. Si hay criterio del negocio o norma se muestra ese, para que el supuesto quede a la vista."""
    base = _base(ficha)
    if base is None:
        return T.IN["sin_origen"]
    dato, negocio = base
    return primera_frase(negocio if _aporta(negocio) else dato)


def filas_cuadro(fichas: dict) -> list[dict]:
    """Una fila por indicador, generada solo desde las fichas."""
    return [dict(id=i, indicador=T.NOMBRES.get(i, f["nombre"]), verde=f["umbral"]["verde"], ambar=f["umbral"]["ambar"],
                 rojo=f["umbral"]["rojo"], origen=origen(f), como=como_se_obtuvo(f), fuente=f["fuente_dato"],
                 limite=primera_frase(f["limitaciones"])) for i, f in fichas.items()]


def cuadro(fichas: dict, corta=False):
    """Tabla «De dónde salen los umbrales»; la versión corta solo trae indicador, rangos y origen."""
    claves = ["indicador", "verde", "ambar", "rojo", "origen"] + ([] if corta else ["como", "fuente", "limite"])
    filas = [[f"<b>{escape(x[c])}</b>" if c == "indicador" else escape(x[c]) for c in claves] for x in filas_cuadro(fichas)]
    E.tabla_html(T.IN["columnas_corta" if corta else "columnas"], filas, compacta=True)


def _tarjeta(kpi, ficha):
    estado = kpi["estado"]
    rangos = "".join(f"<li><b>{nombre}:</b> {escape(ficha['umbral'][clave])}</li>" for clave, nombre in T.IN["rangos"])
    clase = "bg-tarjeta bg-kpi urgente" if estado == "rojo" else "bg-tarjeta bg-kpi"
    color, fondo = E.ESTADOS.get(estado, E.ESTADOS["sin_dato"])[1:]
    return (f"<div class='{clase}' style='--c:{color};--f:{fondo}'><div class='ti'>{escape(T.NOMBRES[kpi['id']])}</div>"
            f"<div class='va'>{escape(E.valor_kpi(kpi['id'], kpi['valor']))}</div>{E.chip(estado, _palabra(estado))}"
            f"<div class='de'>{escape(kpi['lectura'])}</div><ul>{rangos}</ul>"
            f"<div class='de'><b>{T.IN['por_que']}:</b> {escape(por_que_limite(ficha))}</div>"
            f"<div class='de'><b>{T.IN['accion']}:</b> {escape(ficha['accion_sugerida'])}</div></div>")


def _palabra(estado):
    return {"verde": "Verde: normal", "ambar": "Ámbar: atención", "rojo": "Rojo: urgente"}.get(estado, "Sin dato")


def _diseno(kpi, ficha):
    st.subheader(T.IN["diseno_titulo"])
    st.caption(T.IN["diseno_nota"])
    um = ficha["umbral"]
    E.tarjetas([f"<div class='bg-tarjeta bg-kpi' style='--c:#6B7280;--f:#FFFFFF'><div class='ti'>{escape(T.NOMBRES[_DISENO])}</div>"
                f"<div class='va'>{escape(E.valor_kpi(_DISENO, kpi['valor']))}</div>"
                f"<span class='bg-chip' style='--c:#4B5563;--f:#F3F4F6'>{T.IN['diseno_titulo']}: no se mide</span>"
                f"<ul><li><b>Verde:</b> {escape(um['verde'])}</li><li><b>Ámbar:</b> {escape(um['ambar'])}</li>"
                f"<li><b>Rojo:</b> {escape(um['rojo'])}</li></ul>"
                f"<div class='de'><b>{T.IN['por_que']}:</b> {escape(por_que_limite(ficha))}</div>"
                f"<div class='de'><b>{T.IN['accion']}:</b> {escape(ficha['accion_sugerida'])}</div></div>"])


def mostrar(sv, semana):
    st.markdown(f"<div class='bg-titular'>{T.IN['titulo']}</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='bg-sub'>{escape(E.semana_simple(semana))}. {escape(T.IN['intro'])}</div>", unsafe_allow_html=True)
    try:
        fichas = P.fichas(sv)
        kpis = {k["id"]: k for k in sv.resumen_kpis(semana)}
        E.que_veo("indicadores")
        for grupo, ids in T.GRUPOS:
            st.subheader(grupo)
            st.caption(T.IN["grupo_nota"][grupo])
            if grupo == "Señales de contexto":
                E.que_veo("senales_contexto")
            E.leyenda("indicadores")
            E.tarjetas([_tarjeta(kpis[i], fichas[i]) for i in ids if i in kpis])
        if _DISENO in kpis:
            _diseno(kpis[_DISENO], fichas[_DISENO])
        st.subheader(T.IN["cuadro_titulo"])
        st.caption(T.IN["cuadro_nota"])
        cuadro(fichas)
        with st.expander(T.IN["texto_completo"]):
            for i, f in fichas.items():
                b = f.get("base_del_umbral") or {}
                st.markdown(f"**{T.NOMBRES.get(i, f['nombre'])}**  \n"
                            f"{T.IN['dato']}: {b.get('dato pasado') or T.IN['sin_origen']}  \n"
                            f"{T.IN['negocio']}: {b.get('experiencia del negocio') or T.IN['sin_origen']}  \n"
                            f"Límite conocido: {f.get('limitaciones', '')}")
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Indicadores: %s", e)
        st.error(T.IN["error"])
