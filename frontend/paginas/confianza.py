"""Página «Confianza del modelo»: los tres indicadores de control en palabras, con semáforo y umbral visible.

Los valores, umbrales y estados vienen de confianza_modelo(semana) (que usa kpis.py). Aquí solo se les da formato.
"""
import logging

import streamlit as st

import textos as T
from paginas.que_hacer import COLOR, banner, esc, estilos, semana_actual

_CSS = """<style>
.c2-barra {position:relative; height:22px; background:#E5E7EB; border-radius:11px; margin:12px 0 6px 0;}
.c2-barra .v {height:100%; border-radius:11px; background:var(--c);}
.c2-barra .u {position:absolute; top:-6px; width:4px; height:34px; margin-left:-2px; background:#111827;}
.c2-frase {font-size:1.15rem; line-height:1.45; margin:4px 0;}
.c2-hist {display:grid; grid-template-columns:repeat(auto-fit, minmax(118px, 1fr)); gap:8px; margin-bottom:12px;}
.c2-hist div {border:2px solid var(--c); border-radius:8px; padding:8px; text-align:center; background:#FFFFFF; color:#111827;
              font-size:0.85rem;}
</style>"""

# frase, divisor para decirlo en lenguaje simple y si el umbral es un mínimo
_FORMA = {"control_mae_movil": ("frase_mae", 1, False),
          "control_recall_alerta": ("frase_recall", 10, True),   # % -> de cada 10
          "control_falsas_alarmas": ("frase_fa", 1, False)}      # % -> de cada 100


def _numeros(valor, umbral, forma):
    """Números redondos; si al redondear el valor y el umbral parecen iguales, se muestra un decimal."""
    if forma == "frase_mae":
        return f"{valor:.1f}", f"{umbral:.1f}"
    a, b = f"{valor:.0f}", f"{umbral:.0f}"
    if a == b:
        a, b = f"{valor:.1f}", f"{umbral:.1f}"
    return a, b


def _tope(id_, valor, umbral):
    """Largo de la barra (solo dibujo, no es un umbral)."""
    if id_ == "control_recall_alerta":
        return 100.0
    return max(umbral * 2, (valor or 0) * 1.1)


def _indicador(i):
    forma, divisor, minimo = _FORMA.get(i["id"], ("frase_mae", 1, False))
    estado = i["estado"] if i["estado"] in COLOR else "sin_dato"
    valor, umbral = i["valor"], i["umbral"]
    with st.container(border=True):
        izq, der = st.columns([3, 1])
        izq.subheader(i["nombre"], help=T.CM["que_mide"].format(ayuda=i.get("ayuda", ""), tecnico=i.get("nombre_tecnico", "")))
        der.markdown(f"**{T.CM['icono_indicador'][estado]} {T.CM['estado_indicador'][estado]}**")
        if valor is None:
            st.markdown(f"<p class='c2-frase'>{esc(T.CM['frase_sin_dato'])}</p>", unsafe_allow_html=True)
            marca = _numeros(umbral / divisor, umbral / divisor, forma)[1]
        else:
            v, marca = _numeros(valor / divisor, umbral / divisor, forma)
            st.markdown(f"<p class='c2-frase'>{esc(T.CM[forma].format(valor=v, umbral=marca))}</p>", unsafe_allow_html=True)
        tope = _tope(i["id"], valor, umbral)
        ancho = 0 if valor is None else min(100, 100 * valor / tope)
        st.markdown(f"<div class='c2-barra' style='--c:{COLOR[estado]}' role='img' aria-label='{esc(i['nombre'])}'>"
                    f"<div class='v' style='width:{ancho:.1f}%'></div>"
                    f"<div class='u' style='left:{min(100, 100 * umbral / tope):.1f}%'></div></div>", unsafe_allow_html=True)
        st.caption(T.CM["umbral_min" if minimo else "umbral_max"].format(umbral=marca))
        if estado == "rojo" and i.get("accion"):
            st.warning(T.CM["accion"].format(accion=i["accion"]))


@st.cache_data(show_spinner=False)
def _historial(_sv, evaluada, version):
    """Estado del modelo en las últimas 8 semanas con dato real: [(semana, estado), ...]."""
    k = _sv.kpis_control()
    if k is None or len(k) == 0:
        return []
    semanas = sorted(s for s in k["semana_base"] if evaluada is None or s <= evaluada)[-8:]
    return [(s, _sv.confianza_modelo(s)["estado"]) for s in semanas]


def render(servicio):
    estilos()
    st.markdown(_CSS, unsafe_allow_html=True)
    st.header(T.CM["titulo"])
    st.write(T.CM["intro"])
    try:
        semana = semana_actual(servicio)
        c = servicio.confianza_modelo(semana)
        estado = c["estado"] if c["estado"] in COLOR else "sin_dato"
        evaluada = c.get("semana_evaluada")
        sobre = T.semana_larga(semana)
        detalle = c["mensaje"] + (" " + T.CM["evaluado"].format(semana=T.semana_corta(evaluada).lower()) if evaluada else "")
        banner(estado, sobre, f"{T.ESTADO_ICONO[estado]} {c.get('titulo') or T.CM['estados'][estado]}", detalle)
        for i in c["indicadores"]:
            _indicador(i)
        st.subheader(T.CM["historial_titulo"])
        h = _historial(servicio, evaluada, servicio.ultima_semana())
        if not h:
            st.info(T.CM["historial_vacio"])
        else:
            st.caption(T.CM["historial_nota"])
            casillas = "".join(
                f"<div style='--c:{COLOR.get(e, COLOR['sin_dato'])}'>{esc(T.semana_corta(s).removeprefix('Semana del '))}<br>"
                f"<b>{T.ESTADO_ICONO.get(e, '⚪')} {esc(T.CM['estados'].get(e, T.SIN_DATO))}</b></div>" for s, e in h)
            st.markdown(f"<div class='c2-hist'>{casillas}</div>", unsafe_allow_html=True)
        st.caption(c.get("nota", ""))
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Confianza del modelo: %s", e)
        st.error(T.CM["error"])
