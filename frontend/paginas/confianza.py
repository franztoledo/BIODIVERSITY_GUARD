"""Página «Confianza del modelo»: los tres indicadores de control en palabras, con semáforo y umbral visible.

Los valores, umbrales y estados vienen de confianza_modelo(semana) (que usa kpis.py). Aquí solo se les da formato.
"""
import logging

import streamlit as st

import estilos as E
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


def _numeros(valor, umbral):
    """Un decimal: redondear a enteros mostraba el mínimo 3.3 como "3" y el máximo 5.2 como "5"."""
    return f"{valor:.1f}", f"{umbral:.1f}"


def _tope(id_, valor, umbral):
    """Largo de la barra (solo dibujo, no es un umbral)."""
    if id_ == "control_recall_alerta":
        return 100.0
    return max(umbral * 2, (valor or 0) * 1.1)


def _exacto(id_, p):
    """Texto pequeño con el umbral exacto y las semanas con que se mide."""
    plantilla, umbral, ventana = {
        "control_mae_movil": ("exacto_max", f"{p['mae_max']:.3f}", p["ventana_error"]),
        "control_recall_alerta": ("exacto_min", f"{p['recall_min']:.3f}", p["ventana_alertas"]),
        "control_falsas_alarmas": ("exacto_max", f"{p['fa_max']:.4f}", p["ventana_alertas"])}[id_]
    return T.CM[plantilla].format(umbral=umbral, ventana=ventana)


def _indicador(i, p):
    forma, divisor, minimo = _FORMA.get(i["id"], ("frase_mae", 1, False))
    estado = i["estado"] if i["estado"] in COLOR else "sin_dato"
    valor, umbral = i["valor"], i["umbral"]
    with st.container(border=True):
        izq, der = st.columns([3, 1])
        izq.subheader(i["nombre"], help=T.CM["que_mide"].format(ayuda=i.get("ayuda", ""), tecnico=i.get("nombre_tecnico", "")))
        der.markdown(E.chip(estado, T.CM["estado_indicador"][estado]), unsafe_allow_html=True)
        if valor is None:
            st.markdown(f"<p class='c2-frase'>{esc(T.CM['frase_sin_dato'])}</p>", unsafe_allow_html=True)
            marca = _numeros(umbral / divisor, umbral / divisor)[1]
        else:
            v, marca = _numeros(valor / divisor, umbral / divisor)
            st.markdown(f"<p class='c2-frase'>{esc(T.CM[forma].format(valor=v, umbral=marca))}</p>", unsafe_allow_html=True)
        st.markdown(f"<div class='bg-chica'>{esc(_exacto(i['id'], p))}</div>", unsafe_allow_html=True)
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
    E.aplicar()
    st.markdown(_CSS, unsafe_allow_html=True)
    st.header(T.CM["titulo"])
    st.write(T.CM["intro"])
    try:
        semana = semana_actual(servicio)
        c = servicio.confianza_modelo(semana)
        p, m = servicio.parametros_control(), servicio.metricas_frentes()
        estado = c["estado"] if c["estado"] in COLOR else "sin_dato"
        evaluada = c.get("semana_evaluada")
        sobre = T.semana_larga(semana)
        detalle = c["mensaje"] + (" " + T.CM["evaluado"].format(semana=T.semana_corta(evaluada).lower()) if evaluada else "")
        E.que_veo("confianza")
        banner(estado, sobre, c.get("titulo") or T.CM["estados"][estado], detalle)

        st.subheader(T.FRENTE1)
        st.write(T.CM["f1_prueba"].format(periodo=m["periodo"], e7=f"{m['error_7d']:.1f}", e30=f"{m['error_30d']:.1f}"))
        st.caption(T.CM["f1_control"] + " " + T.CM["ventanas"].format(alertas=p["ventana_alertas"], error=p["ventana_error"]))
        E.leyenda("confianza")
        for i in c["indicadores"]:
            _indicador(i, p)
        st.subheader(T.CM["historial_titulo"])
        h = _historial(servicio, evaluada, servicio.ultima_semana())
        if not h:
            st.info(T.CM["historial_vacio"])
        else:
            st.caption(T.CM["historial_nota"])
            casillas = "".join(
                f"<div style='--c:{COLOR.get(e, COLOR['sin_dato'])}'>{esc(T.semana_corta(s).removeprefix('Semana del '))}<br>"
                f"<b>{esc(T.CM['estados'].get(e, T.SIN_DATO))}</b></div>" for s, e in h)
            st.markdown(f"<div class='c2-hist'>{casillas}</div>", unsafe_allow_html=True)
        st.caption(c.get("nota", ""))

        st.subheader(T.FRENTE2)
        with st.container(border=True):
            for frase in (T.CM["f2_f1"].format(valor=f"{m['f1_macro']:.2f}", periodo=m["periodo"]),
                          T.CM["f2_critico"].format(valor=f"{10 * m['recall_critico']:.1f}", periodo=m["periodo"])):
                st.markdown(f"<p class='c2-frase'>{esc(frase)}</p>", unsafe_allow_html=True)
            st.caption(T.CM["f2_nota"])
        st.info(T.COMBINAN)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Confianza del modelo: %s", e)
        st.error(T.CM["error"])
