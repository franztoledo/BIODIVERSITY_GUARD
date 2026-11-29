"""Página «Por qué el modelo es aceptable» (perfil Técnico).

No reentrena ni predice: las cifras salen de metadata_modelos() (modelos_metadata.json), metricas_frentes() y
parametros_control(); la comparación de candidatos, de resultados/*_metricas.csv; las matrices, de
resultados/matrices_confusion_2025.json (backend/generar_matrices.py). Las frases de comparación se arman según cuál cifra
sea mayor, para no afirmar lo que no se cumple.
"""
import logging
import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

import estilos as E
import textos as T
from paginas.que_hacer import esc, estilos, tabla
from textos_modelo import COLOR_ELEGIDO, COLOR_OTROS, MC, MX

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from backend import comparacion_modelos as C  # noqa: E402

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
    st.caption(MC["f1_referencia_abajo"])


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


# ---------------------------------------------------------------- comparación de modelos
def _firma(*rutas) -> tuple:
    """Fecha de los archivos: si cambian, la caché se recalcula."""
    return tuple(Path(r).stat().st_mtime if Path(r).exists() else 0 for r in rutas)


@st.cache_data(show_spinner=False)
def _metricas(firma):
    return C.cargar_metricas()


@st.cache_data(show_spinner=False)
def _matrices(firma):
    return C.leer_matrices()


def etiqueta(fila: dict) -> str:
    """Nombre de una barra: modelo y configuración."""
    config = C.configuracion_texto(fila, MC)
    nombre = C.NOMBRES[fila["modelo"]]
    return nombre if config == MC["sin_configuracion"] else f"{nombre}, {config}"


def figura_comparacion(c: dict) -> go.Figure:
    """Barras horizontales, de mejor (arriba) a peor, con la variación entre pruebas."""
    f, b = c["frente"], c["barras"]
    filas = b.to_dict("records")
    valores = [C.numero(r["cv"], f) + (f"  {MC['elegido']}" if r["elegido"] else "") for r in filas]
    nombres = [etiqueta(r) for r in filas]
    figura = go.Figure(go.Bar(
        x=b.cv, y=nombres, orientation="h", marker_color=[COLOR_ELEGIDO if r["elegido"] else COLOR_OTROS for r in filas],
        error_x=dict(type="data", array=b.desv, color="#4B5563", thickness=1, width=4),
        customdata=valores, hovertemplate="%{y}: %{customdata}<extra></extra>"))
    # el valor va al principio de cada barra: al final lo taparía la línea de variación
    for nombre, texto, r in zip(nombres, valores, filas):
        figura.add_annotation(x=0, y=nombre, text=f"<b>{texto}</b>" if r["elegido"] else texto, showarrow=False,
                              xanchor="left", xshift=6, font=dict(color="#FFFFFF" if r["elegido"] else "#111827", size=13))
    figura.update_layout(height=70 + 44 * len(filas), margin=dict(l=10, r=10, t=10, b=40), showlegend=False,
                         plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
    figura.update_yaxes(autorange="reversed", automargin=True)
    figura.update_xaxes(title_text=MC["eje"][f], rangemode="tozero", gridcolor="#E5E7EB", automargin=True)
    return figura


def _comparacion(meta):
    st.subheader(MC["titulo"])
    E.que_veo("comparacion_modelos")
    st.write(MC["criterio"])
    try:
        metricas = _metricas(_firma(C.RUTA_AVANZADO, C.RUTA_BASE))
    except OSError:
        st.info(MC["sin_datos"])
        return
    E.leyenda("comparacion_modelos")
    for frente, pestana in zip(C.FRENTES, st.tabs([MC["pestanas"][f] for f in C.FRENTES])):
        with pestana:
            c = C.comparar(metricas, meta, frente)
            frase = C.frases(c, MC)
            st.plotly_chart(figura_comparacion(c), width="stretch", key=f"cmp_{frente}", config={"displayModeBar": False})
            if frase["nota"]:
                st.caption(frase["nota"])
            tabla(MC["columnas"], [[
                esc(C.NOMBRES[r["modelo"]]), esc(C.configuracion_texto(r, MC)), C.numero(r["cv"], frente),
                C.numero(r["p2025"], frente), f"<b>{MC['si']}</b>" if r["elegido"] else MC["no"],
            ] for r in c["barras"].to_dict("records")])
            st.caption(MC["tabla_nota"])
            st.markdown("\n".join(f"- {t}" for t in [frase["validacion"], frase["prueba"], *frase["referencias"],
                                                     MC["criterio_sisam"][c["elegido"]["sisam"]]]))


# ---------------------------------------------------------------- matrices de confusión
def figura_matriz(matriz, filas, columnas) -> go.Figure:
    """Mapa de calor de un solo tono: color = porcentaje de la fila; texto = casos y porcentaje."""
    pct = C.porcentajes_fila(matriz)
    figura = go.Figure(go.Heatmap(
        z=pct, x=columnas, y=filas, colorscale="Blues", reversescale=False, zmin=0, zmax=100, showscale=False,
        xgap=2, ygap=2, text=[[f"{n:,}<br>{p:.0f} %" for n, p in zip(fn, fp)] for fn, fp in zip(matriz, pct)],
        texttemplate="%{text}", textfont=dict(size=14), hovertemplate="%{y}. %{x}.<br>%{text}<extra></extra>"))
    figura.update_layout(height=110 + 75 * len(filas), margin=dict(l=10, r=10, t=40, b=10), paper_bgcolor="#FFFFFF")
    figura.update_yaxes(autorange="reversed", automargin=True, title_text=MX["eje_real"])
    figura.update_xaxes(side="top", automargin=True, title_text=MX["eje_predicho"])
    return figura


def frases_riesgo(datos: dict) -> list[str]:
    """Aciertos por clase, las dos confusiones más frecuentes y el error de una sola clase."""
    clases, m = datos["clases"], datos["matriz"]
    medidas, pct = C.metricas_matriz(m), C.porcentajes_fila(m)
    frases = [MX["por_clase"].format(clase=cl, plural=MX["plural"][cl], recall=f"{10 * medidas['recall'][i]:.0f}",
                                     precision=f"{10 * medidas['precision'][i]:.0f}") for i, cl in enumerate(clases)]
    pares = [MX["confusion"].format(real=clases[i], predicho=clases[j], casos=f"{n:,}", pct=f"{pct[i][j]:.0f}",
                                    plural=MX["plural"][clases[i]]) for i, j, n in C.confusiones(m)]
    frases.append(MX["confusiones_titulo"] + "; ".join(pares) + ".")
    frases.append(MX["una_clase"].format(pct=f"{C.errores_de_una_clase(m):.0f}"))
    return frases


def frases_alerta(datos: dict) -> list[str]:
    (vn, fp), (fn, vp) = datos["matriz"]
    recall = vp / (vp + fn)
    return [MX["alerta_recall"].format(n=f"{10 * recall:.0f}", pct=f"{100 * recall:.1f}"),
            MX["alerta_precision"].format(n=f"{10 * vp / (vp + fp):.0f}"),
            MX["alerta_falsas"].format(pct=f"{100 * fp / (fp + vn):.2f}", semana=f"{fp / datos['semanas']:.1f}",
                                       semanas=datos["semanas"])]


def _confusion(meta):
    st.subheader(MX["titulo"])
    E.que_veo("matriz_confusion")
    st.write(MX["intro"])
    datos = _matrices(_firma(C.RUTA_MATRICES))
    if not datos:
        st.info(MX["sin_archivo"])
        return
    ok = C.verificar(datos, meta)
    E.leyenda("matriz_confusion")
    riesgo, alerta = st.tabs(MX["pestanas"])
    with riesgo:
        if not ok["f2"]:
            st.info(MX["no_publicada"])
        else:
            d = datos["f2"]
            st.plotly_chart(figura_matriz(d["matriz"], [MX["real"].format(clase=c) for c in d["clases"]],
                                          [MX["predicho"].format(clase=c) for c in d["clases"]]),
                            width="stretch", key="mx_f2", config={"displayModeBar": False})
            st.caption(MX["filas"].format(usadas=f"{d['filas_usadas']:,}", total=f"{d['filas_2025']:,}"))
            st.markdown("\n".join(f"- {t}" for t in frases_riesgo(d)))
    with alerta:
        if not ok["alerta"]:
            st.info(MX["no_publicada"])
        else:
            d, a = datos["alerta"], meta["alerta"]
            st.write(MX["alerta_definicion"].format(seca=f"{a['umbral_seca']:.0f}", humeda=f"{a['umbral_humeda']:.0f}",
                                                    k=a["factor_k"]))
            st.plotly_chart(figura_matriz(d["matriz"], MX["alerta_real"], MX["alerta_predicha"]), width="stretch",
                            key="mx_alerta", config={"displayModeBar": False})
            st.markdown("\n".join(f"- {t}" for t in frases_alerta(d)))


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
        _comparacion(meta)
        _confusion(meta)
        _alerta(meta, m)
        _control(p)
        _limites(servicio, meta, m)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Modelo aceptable: %s", e)
        st.error(X["error"])
