"""Página «Detalle técnico»: indicadores originales, fichas y gráficos (Proyección, Riesgo, Contexto, Control).

Movido desde frontend/app.py sin cambiar su lógica ni sus umbrales. Cambios de forma: el servicio llega por render(servicio),
los textos están en textos.py y las secciones se eligen con un selector (antes eran páginas de la barra lateral).
"""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import textos as T
from paginas.que_hacer import semana_actual

X = T.DT

# ------------------------------------------------------------ estilo
ROJO, AMBAR, VERDE, GRIS = "#B71C1C", "#B26A00", "#2E7D32", "#6B7280"
AZUL, AZUL_CLARO = "#1F5A8C", "#9DB7CF"
ICONO = T.ESTADO_ICONO
TEXTO = X["colores"]
COLOR_E = {"verde": VERDE, "ambar": AMBAR, "rojo": ROJO, "sin_dato": GRIS}
# Rojo solo para Muy elevado y Crítico; el resto en tonos neutros
COLOR_NIVEL = {"Sin focos": "#E5E7EB", "Habitual": "#B8C4D0", "Elevado": "#5B7A99", "Muy elevado": ROJO}
COLOR_CLASE = {"Bajo": "#D6DEE6", "Moderado": "#9DB7CF", "Alto": "#4F7399", "Crítico": ROJO, "Sin dato": "#E5E7EB"}
ORDEN_CLASE = ["Bajo", "Moderado", "Alto", "Crítico", "Sin dato"]
ORDEN_NIVEL = ["Sin focos", "Habitual", "Elevado", "Muy elevado"]
ESTADO_COLOR = {"estable": VERDE, "vigilancia": AMBAR, "reentrenar": ROJO, "sin_dato": GRIS}
ESTADO_ICONO = {"estable": "🟢", "vigilancia": "🟠", "reentrenar": "🔴", "sin_dato": "⚪"}

_CSS = """<style>
.dt-kpis {display:grid; grid-template-columns:repeat(auto-fill, minmax(max(215px, calc((100% - 42px) / 4)), 1fr)); gap:14px; margin:8px 0 14px 0;}
.dt-kpi {border:1px solid #D9DEE4; border-top:5px solid var(--c); border-radius:8px; padding:12px 14px; background:#FFFFFF; min-height:300px; box-sizing:border-box; min-width:0;}
.dt-kpi .n {font-size:0.82rem; color:#374151; font-weight:600; min-height:2.4em;}
.dt-kpi .v {font-size:clamp(1.35rem, 2.1vw, 2rem); white-space:nowrap; font-weight:700; color:#111827; line-height:1.2;}
.dt-kpi .u {font-size:0.8rem; color:#4B5563;}
.dt-kpi .e {display:inline-block; margin:6px 0; padding:1px 9px; border-radius:10px; font-size:0.8rem; font-weight:700; color:#fff; background:var(--c);}
.dt-kpi .t {font-size:0.76rem; color:#374151;}
.dt-kpi .l {font-size:0.78rem; color:#111827; margin-top:6px;}
.dt-banner {border-radius:8px; padding:12px 16px; margin:10px 0; background:#F3F4F6; border-left:6px solid var(--c); color:#111827;}
.dt-estado {border-radius:8px; padding:8px 14px; margin:2px 0 10px 0; background:#F3F4F6; border-left:6px solid var(--c); color:#111827;}
</style>"""


# ------------------------------------------------------------ datos (con caché)
# v = última semana: invalida la caché cuando se ingresa una semana nueva. _sv no entra en la llave de la caché.
@st.cache_data(show_spinner=False)
def c_resumen(_sv, s, v): return _sv.resumen_kpis(s)
@st.cache_data(show_spinner=False)
def c_alertas(_sv, s, v): return _sv.tabla_alertas(s)
@st.cache_data(show_spinner=False)
def c_pred(_sv, s, uf, v): return _sv.predicciones(s, uf)
@st.cache_data(show_spinner=False)
def c_serie(_sv, uf, v): return _sv.serie_real_vs_predicho(uf)
@st.cache_data(show_spinner=False)
def c_ctx(_sv, s, v): return _sv.contexto(s)
@st.cache_data(show_spinner=False)
def c_ctrl(_sv, v): return _sv.kpis_control()
@st.cache_data(show_spinner=False)
def c_estado(_sv, v): return _sv.estado_modelo()
@st.cache_data(show_spinner=False)
def c_fichas(_sv, v):
    d = _sv.fichas()
    return {x.get("id"): x for x in d} if isinstance(d, list) else d
@st.cache_data(show_spinner=False)
def c_umbr_ctx(_sv, v): return _sv.umbrales_contexto() if hasattr(_sv, "umbrales_contexto") else None


def vacio(df, msg=X["sin_datos"]):
    if df is None or len(df) == 0:
        st.info(msg)
        return True
    return False


def fmt(v, unidad=""):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return T.SIN_DATO
    return f"{v:,.0f}" if abs(v) >= 100 or float(v).is_integer() else f"{v:,.2f}" if abs(v) < 10 else f"{v:,.1f}"


def cabecera(SEM, EST):
    e = EST.get("estado", "sin_dato")
    st.markdown(f"<div class='dt-estado' style='--c:{ESTADO_COLOR.get(e, GRIS)}'><b>Semana {SEM}</b> · "
                f"{X['estado_modelo']}: {ESTADO_ICONO.get(e, '⚪')} <b>{e.capitalize()}</b>"
                f" · <span style='font-size:.85rem'>{EST.get('mensaje', '')}</span></div>", unsafe_allow_html=True)


def tarjeta(k):
    e = k["estado"]
    if e == "sin_dato" or k["valor"] is None:
        val = T.SIN_DATO
    else:
        val = fmt(k["valor"])
    inv = k["umbral_rojo"] < k["umbral_ambar"]
    sentido = "Menos de" if inv else "Más de"
    return (f"<div class='dt-kpi' style='--c:{COLOR_E[e]}'><div class='n'>{k['nombre']}</div>"
            f"<div class='v'>{val}</div><div class='u'>{k['unidad'] if val != T.SIN_DATO else ''}</div>"
            f"<span class='e'>{ICONO[e]} {TEXTO[e]}</span>"
            f"<div class='t'>Ámbar: {'no se usa' if k['umbral_ambar'] == k['umbral_rojo'] else sentido.lower() + ' ' + fmt(k['umbral_ambar'])} · Rojo: {sentido.lower()} {fmt(k['umbral_rojo'])}</div>"
            f"<div class='l'>{k['lectura']}</div></div>")


# ------------------------------------------------------------ 1. Indicadores (antes «Panel de control»)
def p_panel(SV, SEM, V, EST):
    kp = c_resumen(SV, SEM, V)
    if not kp:
        st.info(X["sin_kpi"])
    else:
        st.markdown("<div class='dt-kpis'>" + "".join(tarjeta(k) for k in kp) + "</div>", unsafe_allow_html=True)
        with st.expander(X["ficha_titulo"]):
            fi = c_fichas(SV, V)
            tabs = st.tabs([k["nombre"] for k in kp])
            for t, k in zip(tabs, kp):
                with t:
                    f = fi.get(k["id"]) if isinstance(fi, dict) else None
                    if not f:
                        st.info(X["sin_ficha"])
                        continue
                    b = f.get("base_umbral") or f.get("base_del_umbral") or {}
                    if not isinstance(b, dict):
                        b = {"dato_pasado": str(b)}
                    um = f.get("umbral")
                    st.markdown(f"**Qué mide.** {f.get('que_mide', '')}")
                    st.markdown(f"**Fórmula.** {f.get('formula', '')}")
                    if isinstance(um, dict):
                        st.markdown("**Umbral.** " + " · ".join(f"{ICONO.get(n, '')} {n.capitalize()}: {tx}" for n, tx in um.items()))
                    st.markdown(f"**Base del umbral, dato pasado.** {b.get('dato_pasado') or b.get('dato pasado', '')}")
                    st.markdown(f"**Base del umbral, negocio.** {b.get('negocio') or b.get('experiencia del negocio', '')}")
                    st.markdown(f"**Limitaciones.** {f.get('limitaciones', '')}")
                    st.markdown(f"**Acción sugerida.** {f.get('accion_sugerida', '')}")
    al = c_alertas(SV, SEM, V)
    if vacio(al, X["sin_alertas_tabla"]):
        return
    sel = al[al.es_alerta].sort_values("prioridad")
    cap = next((k["umbral_ambar"] for k in kp if k["id"] == "alertas_vs_capacidad"), None)
    est_al = next((k["estado"] for k in kp if k["id"] == "alertas_vs_capacidad"), "sin_dato")
    txt = f"<b>{len(sel)} municipios en alerta</b>" + (f"; capacidad base {fmt(cap)}" if cap is not None else "")
    if cap is not None:
        txt += " · " + (X["dentro_capacidad"] if len(sel) <= cap else X["sobre_capacidad"])
    st.markdown(f"<div class='dt-banner' style='--c:{COLOR_E[est_al]}'>{ICONO[est_al]} {txt}</div>", unsafe_allow_html=True)
    if sel.empty:
        st.success(X["sin_alertas"])
        return
    ufs = [X["todos"]] + sorted(sel.uf.unique())
    uf = st.selectbox(X["filtro_estado"], ufs, key="uf_panel")
    t = sel if uf == X["todos"] else sel[sel.uf == uf]
    t = t.rename(columns={"prioridad": "Prioridad", "municipio_norm": "Municipio", "uf": "Estado",
                          "nivel_focos": "Nivel de focos", "focos_7d": "Focos 7 d", "focos_30d": "Focos 30 d",
                          "clase_riesgo": "Clase de riesgo", "prob_critico": "Prob. crítico"})
    cols = ["Prioridad", "Municipio", "Estado", "Nivel de focos", "Focos 7 d", "Focos 30 d", "Clase de riesgo", "Prob. crítico"]

    def pinta(v):
        return f"color:{ROJO};font-weight:700" if v in ("Muy elevado", "Crítico") else ""
    st.dataframe(t[cols].style.map(pinta, subset=["Nivel de focos", "Clase de riesgo"])
                 .format({"Focos 7 d": "{:.1f}", "Focos 30 d": "{:.1f}", "Prob. crítico": "{:.0%}"}, na_rep=T.SIN_DATO),
                 hide_index=True, use_container_width=True, height=360)


# ------------------------------------------------------------ 2. Proyección
def p_proy(SV, SEM, V, EST):
    al = c_alertas(SV, SEM, V)
    ufs = sorted(al.uf.dropna().unique()) if len(al) else []
    uf = st.selectbox(X["estado"], [X["todos"]] + ufs, key="uf_proy")
    ufp = None if uf == X["todos"] else uf
    d = c_pred(SV, SEM, ufp, V)
    if vacio(d):
        return
    a, b = st.columns(2)
    a.metric(X["proy_7"], fmt(d.focos_7d.sum()))
    b.metric(X["proy_30"], fmt(d.focos_30d.sum()))
    g = c_pred(SV, SEM, None, V).groupby("uf")[["focos_7d", "focos_30d"]].sum().reset_index().sort_values("focos_7d", ascending=False)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**{X['por_estado']}**")
        m = g.melt("uf", var_name="Horizonte", value_name="Focos").replace({"focos_7d": "7 días", "focos_30d": "30 días"})
        f = px.bar(m, x="uf", y="Focos", color="Horizonte", barmode="group", color_discrete_map={"7 días": AZUL, "30 días": AZUL_CLARO},
                   labels={"uf": "Estado"})
        f.update_layout(height=340, margin=dict(t=10, b=10), legend=dict(orientation="h", y=1.1))
        st.plotly_chart(f, use_container_width=True)
    with c2:
        st.markdown(f"**{X['por_municipio']}**")
        top = d.sort_values("focos_7d", ascending=False).head(15).iloc[::-1]
        f = go.Figure([go.Bar(y=top.municipio_norm + " (" + top.uf + ")", x=top.focos_7d, name="7 días", orientation="h", marker_color=AZUL),
                       go.Bar(y=top.municipio_norm + " (" + top.uf + ")", x=top.focos_30d, name="30 días", orientation="h", marker_color=AZUL_CLARO)])
        f.update_layout(height=340, margin=dict(t=10, b=10), barmode="group", legend=dict(orientation="h", y=1.1))
        st.plotly_chart(f, use_container_width=True)
    st.markdown(f"**{X['real_vs_pred']}**")
    s = c_serie(SV, ufp, V)
    if not vacio(s):
        f = go.Figure()
        f.add_scatter(x=s.semana, y=s.real_7d, name="Real", line=dict(color=AZUL, width=2), connectgaps=False)
        f.add_scatter(x=s.semana, y=s.pred_7d, name="Predicho", line=dict(color="#E69F00", width=2, dash="dot"))
        f.update_layout(height=320, margin=dict(t=10, b=10), legend=dict(orientation="h", y=1.1), yaxis_title="Focos")
        st.plotly_chart(f, use_container_width=True)
        if s.real_7d.isna().any():
            st.caption(X["sin_linea"])
    st.markdown(f"**{X['mapa']}**")
    al2 = al if ufp is None else al[al.uf == ufp]
    m = d.merge(al2[["municipio_norm", "uf", "nivel_focos"]], on=["municipio_norm", "uf"], how="left").dropna(subset=["lat", "lon"])
    if vacio(m, X["sin_coordenadas"]):
        return
    m["nivel_focos"] = pd.Categorical(m.nivel_focos.fillna("Sin focos"), ORDEN_NIVEL, ordered=True)
    m = m.sort_values("nivel_focos")
    m["tam"] = m.nivel_focos.map({"Sin focos": 4, "Habitual": 6, "Elevado": 9, "Muy elevado": 13}).astype(float)
    f = px.scatter_map(m, lat="lat", lon="lon", color="nivel_focos", size="tam", size_max=13, color_discrete_map=COLOR_NIVEL,
                       category_orders={"nivel_focos": ORDEN_NIVEL}, hover_name="municipio_norm",
                       hover_data={"uf": True, "focos_7d": ":.1f", "focos_30d": ":.1f", "lat": False, "lon": False, "tam": False},
                       zoom=3.2 if ufp is None else 5, height=520, map_style="carto-positron", labels={"nivel_focos": "Nivel de focos"})
    f.update_layout(margin=dict(t=0, b=0, l=0, r=0))
    st.plotly_chart(f, use_container_width=True)


# ------------------------------------------------------------ 3. Riesgo de fuego
def p_riesgo(SV, SEM, V, EST):
    d = c_pred(SV, SEM, None, V)
    if vacio(d):
        return
    sd = (d.clase_riesgo == "Sin dato").sum()
    uf = st.selectbox(X["estado"], [X["todos"]] + sorted(d.uf.unique()), key="uf_riesgo")
    x = d if uf == X["todos"] else d[d.uf == uf]
    c1, c2 = st.columns([1, 1])
    with c1:
        st.markdown(f"**{X['riesgo_distribucion']}**")
        g = d.groupby(["uf", "clase_riesgo"]).size().reset_index(name="Municipios")
        f = px.bar(g, x="uf", y="Municipios", color="clase_riesgo", color_discrete_map=COLOR_CLASE,
                   category_orders={"clase_riesgo": ORDEN_CLASE}, labels={"uf": "Estado", "clase_riesgo": "Clase"})
        f.update_layout(height=380, margin=dict(t=10, b=10), legend=dict(orientation="h", y=1.12))
        st.plotly_chart(f, use_container_width=True)
    with c2:
        st.markdown(f"**{X['riesgo_top']}**")
        t = x.dropna(subset=["prob_critico"]).sort_values("prob_critico", ascending=False).head(15)
        if not vacio(t, X["riesgo_sin_prob"]):
            f = px.bar(t.iloc[::-1], x="prob_critico", y=t.iloc[::-1].municipio_norm + " (" + t.iloc[::-1].uf + ")",
                       labels={"prob_critico": "Prob. crítico", "y": ""}, color_discrete_sequence=[ROJO])
            f.update_layout(height=380, margin=dict(t=10, b=10), xaxis_tickformat=".0%")
            st.plotly_chart(f, use_container_width=True)
    if sd:
        st.caption(X["riesgo_sin_clase"].format(n=sd))
    st.markdown(f"**{X['riesgo_tabla']}**")
    t = x.sort_values("prob_critico", ascending=False)[["municipio_norm", "uf", "clase_riesgo", "prob_bajo", "prob_moderado",
                                                       "prob_alto", "prob_critico"]]
    t.columns = ["Municipio", "Estado", "Clase", "Bajo", "Moderado", "Alto", "Crítico"]
    pc = lambda v: f"color:{ROJO};font-weight:700" if v == "Crítico" else ""  # noqa: E731
    st.dataframe(t.style.map(pc, subset=["Clase"]).format({c: "{:.0%}" for c in ["Bajo", "Moderado", "Alto", "Crítico"]}, na_rep=T.SIN_DATO),
                 hide_index=True, use_container_width=True, height=380)


# ------------------------------------------------------------ 4. Contexto
def p_ctx(SV, SEM, V, EST):
    c = c_ctx(SV, SEM, V)
    if vacio(c, X["ctx_vacio"]):
        return
    um = c_umbr_ctx(SV, V)
    if not um:
        st.info(X["ctx_sin_umbrales"])
        um = {}
    st.caption(X["ctx_nota"])

    def nivel3(v, a, r):
        if v is None or np.isnan(v):
            return T.SIN_DATO
        return "Sobre el umbral crítico" if v > r else "Sobre el umbral intermedio" if v > a else "Dentro de lo habitual"
    COL3 = {T.SIN_DATO: "#E5E7EB", "Dentro de lo habitual": "#B8C4D0", "Sobre el umbral intermedio": "#5B7A99",
            "Sobre el umbral crítico": ROJO}
    t1, t2, t3 = st.tabs(X["ctx_tabs"])
    with t1:
        u = um.get("riesgo_fuego")
        d = c.dropna(subset=["riesgo_fuego_promedio"]).sort_values("riesgo_fuego_promedio", ascending=False)
        if not vacio(d, X["sin_inpe"]):
            if u:
                cz, cl = u["cortes"], u["clases"]
                d["Clase"] = [cl[int(np.searchsorted(cz, v, side="left"))] for v in d.riesgo_fuego_promedio]
                cmap = dict(zip(cl, ["#E5E7EB", "#B8C4D0", "#7F9BB8", "#3F6590", ROJO]))
                f = px.bar(d, x="uf", y="riesgo_fuego_promedio", color="Clase", color_discrete_map=cmap, category_orders={"Clase": cl})
                for z in cz:
                    f.add_hline(y=z, line_dash="dot", line_color=GRIS, line_width=1)
                st.caption("Líneas punteadas: límites de clase (" + ", ".join(fmt(z) for z in cz) + ").")
            else:
                f = px.bar(d, x="uf", y="riesgo_fuego_promedio", color_discrete_sequence=[AZUL])
            f.update_layout(height=360, margin=dict(t=10), xaxis_title="Estado", yaxis_title="Riesgo de fuego promedio")
            st.plotly_chart(f, use_container_width=True)
    with t2:
        d = c.dropna(subset=["pm2_5"]).sort_values("pm2_5", ascending=False)
        if not vacio(d, X["sin_pm"]):
            u = um.get("pm2_5", {})
            if u:
                d["Nivel"] = [nivel3(v, u["ambar"], u["rojo"]) for v in d.pm2_5]
                f = px.bar(d, x="uf", y="pm2_5", color="Nivel", color_discrete_map=COL3)
                f.add_hline(y=u["ambar"], line_dash="dot", line_color=GRIS, annotation_text=f"Intermedio {fmt(u['ambar'])}")
                f.add_hline(y=u["rojo"], line_dash="dash", line_color=ROJO, annotation_text=f"Crítico {fmt(u['rojo'])}")
                st.caption(f"Umbrales ({u.get('unidad', '')}): {u.get('fuente', '')}.")
            else:
                f = px.bar(d, x="uf", y="pm2_5", color_discrete_sequence=[AZUL])
            f.update_layout(height=360, margin=dict(t=10), xaxis_title="Estado", yaxis_title="PM2.5 (µg/m³)")
            st.plotly_chart(f, use_container_width=True)
    with t3:
        d = c.dropna(subset=["deter_area_ha"]).sort_values("deter_area_ha", ascending=False)
        if not vacio(d, X["sin_deter"]):
            u = um.get("deter", {})
            if u:
                d["Nivel"] = [nivel3(v, u["ambar"], u["rojo"]) for v in d.deter_area_ha]
                f = px.bar(d, x="uf", y="deter_area_ha", color="Nivel", color_discrete_map=COL3)
                f.add_hline(y=u["ambar"], line_dash="dot", line_color=GRIS, annotation_text=f"Intermedio {fmt(u['ambar'])}")
                f.add_hline(y=u["rojo"], line_dash="dash", line_color=ROJO, annotation_text=f"Crítico {fmt(u['rojo'])}")
                st.caption(f"Umbrales ({u.get('unidad', '')}): {u.get('fuente', '')}.")
            else:
                f = px.bar(d, x="uf", y="deter_area_ha", color_discrete_sequence=[AZUL])
            f.update_layout(height=360, margin=dict(t=10), xaxis_title="Estado", yaxis_title="Área deforestada (ha)")
            st.plotly_chart(f, use_container_width=True)


# ------------------------------------------------------------ 5. Control
def p_ctrl(SV, SEM, V, EST):
    k = c_ctrl(SV, V)
    if vacio(k, X["ctrl_vacio"]):
        return
    e = EST.get("estado")
    if e == "reentrenar":
        st.error(f"{X['ctrl_reentrenar']} {EST.get('mensaje', '')}")
    elif e == "vigilancia":
        st.warning(f"🟠 {EST.get('mensaje', '')}")
    else:
        st.success(f"🟢 {EST.get('mensaje', '')}")
    u = EST.get("umbrales", {})
    st.caption(X["ctrl_fuera"].format(n=EST.get("semanas_fuera_umbral", 0)))
    tit = X["ctrl_series"]
    series = [("mae_movil_4s", tit[0], u.get("mae_movil_max"), "máximo", 1),
              ("recall_alerta", tit[1], u.get("recall_alerta_min"), "mínimo", 100),
              ("falsas_alarmas", tit[2], u.get("falsas_alarmas_max"), "máximo", 100)]
    cols = st.columns(3)
    for c, (col, titulo, umb, tipo, esc) in zip(cols, series):
        with c:
            f = go.Figure()
            f.add_scatter(x=k.semana_base, y=k[col] * esc, mode="lines", name="Valor", line=dict(color=AZUL, width=2))
            if umb is not None:
                f.add_hline(y=umb * esc, line_dash="dash", line_color=ROJO,
                            annotation_text=f"Umbral {tipo}: {fmt(umb * esc)}", annotation_position="top left")
            f.update_layout(height=320, margin=dict(t=40, b=10, l=10, r=10), title=dict(text=titulo, font=dict(size=14)), showlegend=False)
            st.plotly_chart(f, use_container_width=True)
    t = k.rename(columns={"semana_base": "Semana", "mae_movil_4s": "Error móvil 4 s", "recall_alerta": "Recall", "falsas_alarmas": "Falsas alarmas", "estado": "Estado"})
    t["Estado"] = t["Estado"].map({"dentro": "🟢 Dentro", "fuera": "🔴 Fuera de umbral"}).fillna(t["Estado"])
    with st.expander(X["ctrl_tabla"]):
        st.dataframe(t.sort_values("Semana", ascending=False).style.format({"Error móvil 4 s": "{:.2f}", "Recall": "{:.1%}", "Falsas alarmas": "{:.1%}"}, na_rep=T.SIN_DATO),
                     hide_index=True, use_container_width=True)


def render(servicio):
    st.markdown(_CSS, unsafe_allow_html=True)
    st.header(X["titulo"])
    st.caption(X["intro"])
    semana = semana_actual(servicio)
    ultima = servicio.ultima_semana()
    estado = c_estado(servicio, ultima)
    cabecera(semana, estado)
    # selector y no pestañas: solo se calcula la sección visible y los mapas se dibujan con su ancho real
    nombres = X["secciones"]
    elegida = st.radio(X["seccion"], nombres, horizontal=True, key="c2_dt_seccion")
    dict(zip(nombres, [p_panel, p_proy, p_riesgo, p_ctx, p_ctrl]))[elegida](servicio, semana, ultima, estado)
