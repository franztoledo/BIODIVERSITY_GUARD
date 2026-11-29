"""Página «Por qué el modelo es aceptable» (perfil Técnico).

No reentrena ni recalcula nada: las cifras salen de metadata_modelos() (modelos_metadata.json), metricas_frentes() y
parametros_control(). Las frases de comparación se arman según cuál cifra sea mayor, para no afirmar lo que no se cumple.
"""
import logging

import streamlit as st

import estilos as E
import textos as T
from paginas.que_hacer import esc, estilos, tabla

X = T.MA


def _pct(v) -> str:
    return f"{100 * v:.1f} %"


def _frente1(meta, m):
    st.subheader(T.FRENTE1)
    filas = []
    for clave, dias, error_2025 in (("f1_7d", 7, m["error_7d"]), ("f1_30d", 30, m["error_30d"])):
        info = meta["modelos"][clave]
        val = info["metricas"]["validacion"]["MAE"]
        filas.append([f"<b>{dias} días</b> ({esc(info['algoritmo'])})", f"{val['media']:.2f} (varía {val['desv']:.2f} entre pruebas)",
                      f"{error_2025:.2f}"])
        st.write(X["f1_frase"].format(dias=dias, validacion=f"{val['media']:.1f}", prueba=f"{error_2025:.1f}",
                                      periodo=m["periodo"]))
    tabla([X["f1_horizonte"], X["f1_validacion"], X["col_prueba"].format(periodo=m["periodo"])], filas)
    st.caption(X["f1_sin_referencia"])


def _frente2(meta, m):
    st.subheader(T.FRENTE2)
    val = meta["modelos"]["f2"]["metricas"]["validacion"]
    st.write(X["f2_intro"].format(algoritmo=meta["modelos"]["f2"]["algoritmo"]))
    tabla([X["col_medida"], X["col_validacion"], X["col_prueba"].format(periodo=m["periodo"])], [
        [esc(X["f2_f1"]), f"{val['F1_macro']['media']:.3f}", f"{m['f1_macro']:.3f}"],
        [esc(X["f2_recall"]), f"{val['recall_critico']['media']:.3f}", f"{m['recall_critico']:.3f}"],
    ])
    st.caption(X["f2_nota"].format(desv=f"{val['recall_critico']['desv']:.2f}"))


def _alerta(meta, m):
    st.subheader(X["alerta_titulo"])
    a = meta["alerta"]
    val, prueba = a["metricas_validacion"], a["metricas_2025"]
    st.write(X["alerta_regla"].format(k=a["factor_k"], seca=f"{a['umbral_seca']:.0f}", humeda=f"{a['umbral_humeda']:.0f}"))
    filas = []
    for texto, campo in ((X["alerta_recall"], "recall"), (X["alerta_precision"], "precision"), (X["alerta_fa"], "falsas_alarmas")):
        filas.append([esc(texto), _pct(val["calibrado"][campo]), _pct(val["persistencia"][campo]),
                      _pct(prueba["calibrado"][campo]), _pct(prueba["persistencia"][campo])])
    periodo = m["periodo"]
    tabla([X["col_medida"], X["alerta_modelo_val"], X["alerta_ref_val"], X["alerta_modelo"].format(periodo=periodo),
           X["alerta_ref"].format(periodo=periodo)], filas)
    c, p = prueba["calibrado"], prueba["persistencia"]
    st.write(X["alerta_comparacion"].format(
        periodo=periodo,
        recall=X["menos" if c["recall"] < p["recall"] else "mas"],
        fa=X["menos" if c["falsas_alarmas_por_semana"] < p["falsas_alarmas_por_semana"] else "mas"],
        modelo=f"{c['falsas_alarmas_por_semana']:.1f}", referencia=f"{p['falsas_alarmas_por_semana']:.1f}"))


def _control(p):
    st.subheader(X["control_titulo"])
    tabla([X["col_medida"], X["control_limite"], X["control_ventana"]], [
        [esc(X["control_mae"]), f"Máximo {p['mae_max']:.3f} focos por municipio", f"{p['ventana_error']} semanas"],
        [esc(X["control_recall"]), f"Mínimo {p['recall_min']:.3f}", f"{p['ventana_alertas']} semanas"],
        [esc(X["control_fa"]), f"Máximo {p['fa_max']:.4f}", f"{p['ventana_alertas']} semanas"],
    ])
    st.markdown(X["control_regla"])


def razones(meta, m, p) -> list[str]:
    """Frases de «Por qué estos valores son aceptables», armadas desde las cifras."""
    periodo = m["periodo"]
    f1, f2 = meta["modelos"]["f1_7d"]["metricas"]["validacion"], meta["modelos"]["f2"]["metricas"]["validacion"]
    comp = meta["kpi_control"]["comprobacion_2025"]
    frases = [X["razon_no_visto"].format(periodo=periodo, hasta=E.fecha_simple(meta["entrenamiento"]["hasta"]))]
    frases.append(X["razon_error"].format(
        periodo=periodo, prueba=f"{m['error_7d']:.2f}", validacion=f"{f1['MAE']['media']:.2f}",
        juicio=X["no_empeora" if m["error_7d"] <= f1["MAE"]["media"] else "empeora"]))
    dentro = (comp["recall_alerta"] >= p["recall_min"] and comp["tasa_falsas_alarmas"] <= p["fa_max"])
    frases.append(X["razon_control"].format(
        periodo=periodo, fuera=comp["semanas_mae_movil_sobre_umbral"], total=comp["semanas_evaluadas"],
        recall=f"{comp['recall_alerta']:.3f}", fa=f"{comp['tasa_falsas_alarmas']:.4f}",
        juicio=X["dentro" if dentro else "fuera"]))
    frases.append(X["razon_riesgo"].format(
        periodo=periodo, prueba=f"{m['f1_macro']:.2f}", validacion=f"{f2['F1_macro']['media']:.2f}",
        juicio=X["se_sostiene" if m["f1_macro"] >= f2["F1_macro"]["media"] else "baja"]))
    return frases


def _limites(servicio, meta, m):
    st.subheader(X["limites_titulo"])
    c = meta["alerta"]["metricas_2025"]["calibrado"]
    capacidad = servicio.resumen_ejecutivo(servicio.ultima_semana())["capacidad"]
    lineas = [X["limite_falsas"].format(periodo=m["periodo"], fa=f"{c['falsas_alarmas_por_semana']:.1f}",
                                        perdidas=f"{10 * (1 - c['recall']):.0f}")]
    lineas += [x.format(capacidad=capacidad) for x in T.AY["limites"]]
    st.markdown("\n".join(f"- {x}" for x in lineas))
    st.subheader(X["etica_titulo"])
    st.markdown("\n".join(f"- {x}" for x in T.AY["etica"]))


def render(servicio):
    estilos()
    E.aplicar()
    st.header(X["titulo"])
    E.que_veo("modelo_aceptable")
    try:
        meta, m, p = servicio.metadata_modelos(), servicio.metricas_frentes(), servicio.parametros_control()
        st.subheader(X["razones_titulo"])
        st.markdown("\n".join(f"- {x}" for x in razones(meta, m, p)))
        _frente1(meta, m)
        _frente2(meta, m)
        _alerta(meta, m)
        _control(p)
        _limites(servicio, meta, m)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Modelo aceptable: %s", e)
        st.error(X["error"])
