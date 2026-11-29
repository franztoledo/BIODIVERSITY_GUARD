"""Buscar municipio (perfil Gestión): situación de la semana, historial y avisos de un municipio."""
import logging
import unicodedata
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import estilos as E
import paginas as P
import textos_t2 as T2
from paginas import incidentes as IC

X = T2.BM


def opciones(municipios: pd.DataFrame) -> dict:
    """{'Nombre (UF)': fila} ordenado por nombre."""
    d = municipios.sort_values(["municipio", "uf"])
    return {f"{r['municipio']} ({r['uf']})": r for r in d.to_dict("records")}


def sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto)) if unicodedata.category(c) != "Mn").casefold()


def dato(fila: dict, columna: str, decimales=None) -> str:
    """Valor de la ficha como texto; 'Sin dato' si la columna falta o está vacía."""
    v = fila.get(columna)
    if v is None or (not isinstance(v, str) and pd.isna(v)) or v == "":
        return X["sin_dato"]
    return str(v) if decimales is None else E.numero(float(v), decimales)


def grupo(es_alerta, nivel) -> str:
    """Las tres clases de punto de la leyenda de alertas."""
    return "Urgente" if nivel == "Urgente" else "Atención" if es_alerta else X["resto"]


def cuadro_historial(h: pd.DataFrame) -> pd.DataFrame:
    """Historial tal como se muestra, de la semana más reciente a la más antigua."""
    filas = [{X["col_semana"]: f"{r['semana'][8:10]}/{r['semana'][5:7]}/{r['semana'][:4]}",
              X["focos7"]: dato(r, "focos_7d", 1), X["focos30"]: dato(r, "focos_30d", 1), X["nivel"]: dato(r, "nivel"),
              X["col_alerta"]: X["si"] if r.get("es_alerta") else X["no"], X["col_riesgo"]: dato(r, "clase_riesgo")}
             for r in h.sort_values("semana", ascending=False).to_dict("records")]
    return pd.DataFrame(filas)


def _grafico(h: pd.DataFrame) -> go.Figure:
    d = h.sort_values("semana")
    x = [f"{s[8:10]}/{s[5:7]}/{s[2:4]}" for s in d.semana]
    grupos = [grupo(a, n) for a, n in zip(d.es_alerta, d.nivel)]
    color = {"Urgente": E.MAPA_URGENTE, "Atención": E.MAPA_ATENCION, X["resto"]: E.MAPA_RESTO}
    tam = {"Urgente": 15, "Atención": 12, X["resto"]: 8}
    f = go.Figure(go.Scatter(
        x=x, y=d.focos_7d, mode="lines+markers", line=dict(color="#6B7280", width=1),
        marker=dict(color=[color[g] for g in grupos], size=[tam[g] for g in grupos], line=dict(color="#374151", width=1)),
        customdata=[[g, n] for g, n in zip(grupos, d.nivel)],
        hovertemplate="%{x}<br>Focos esperados: %{y:.1f}<br>%{customdata[0]}. Nivel: %{customdata[1]}<extra></extra>"))
    f.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
                    showlegend=False)
    f.update_xaxes(type="category", automargin=True)
    f.update_yaxes(title_text=X["eje"], rangemode="tozero", gridcolor="#E5E7EB", automargin=True)
    return f


def _situacion(sv, semana, fila):
    st.subheader(X["situacion"])
    st.caption(E.semana_simple(semana))
    nivel = dato(fila, "nivel")
    en_alerta = fila.get("es_alerta")
    riesgo = dato(fila, "clase_riesgo")
    E.leyenda("riesgo_f2")
    E.tabla_html([X["nivel"], X["en_alerta"], X["riesgo"], X["focos7"], X["focos30"]], [[
        E.chip_nivel(nivel), X["sin_dato"] if en_alerta is None else X["si"] if en_alerta else X["no"],
        E.chip_riesgo(riesgo), dato(fila, "focos_7d", 1), dato(fila, "focos_30d", 1)]], numericas=(3, 4))
    st.markdown(f"**{X['accion']}:** {escape(dato(fila, 'accion'))}")
    plan = sv.plan_por_estado(semana)
    p = plan[plan.uf == fila.get("uf")]
    if not p.empty:
        r = p.iloc[0].to_dict()
        st.markdown(f"**{X['plan'].format(estado=escape(dato(r, 'estado_nombre')))}:** {escape(dato(r, 'accion_principal'))} "
                    f"{X['avisar']}: {escape(dato(r, 'avisar_a'))}")


def _historial(sv, fila):
    st.subheader(X["historial"])
    h = sv.historial_municipio(fila.get("municipio_norm"), fila.get("uf"))
    if h.empty:
        st.info(X["sin_historial"])
        return
    st.caption(X["grafico"])
    E.leyenda("alertas_municipio")
    st.plotly_chart(_grafico(h), width="stretch", key="bm_grafico", config={"displayModeBar": False})
    t = cuadro_historial(h)
    with st.container(height=min(420, 90 + 40 * len(t)), border=False):
        E.tabla_html(list(t.columns), [[escape(str(v)) for v in f] for f in t.itertuples(index=False, name=None)], compacta=True)
    st.download_button(X["descargar"], t.to_csv(index=False).encode("utf-8-sig"),
                       X["archivo"].format(municipio=sin_tildes(fila["municipio"]).replace(" ", "_"), uf=fila["uf"]), "text/csv",
                       key="bm_csv")


def _incidentes(sv, fila):
    if not getattr(sv, "tipos_incidente", lambda: [])():
        return
    d = sv.listar_incidentes(municipio=fila.get("municipio_norm"), uf=fila.get("uf"))
    if d.empty:
        return
    st.subheader(X["incidentes"])
    E.leyenda("incidentes")
    E.tabla_html(T2.IC["columnas"], [IC.fila_incidente(r) for r in d.itertuples()], compacta=True)


def mostrar(sv, semana):
    st.header(X["titulo"])
    E.que_veo("buscar_municipio")
    try:
        municipios = P.municipios(sv, sv.__name__, semana, st.session_state.get("version_datos", ""))
        if municipios.empty:
            st.info(X["sin_municipios"])
            return
        lista = opciones(municipios)
        elegido = st.selectbox(X["buscar"], list(lista), index=None, placeholder=X["elegir"], key="bm_municipio")
        if elegido is None:
            st.info(X["indicacion"].format(n=len(lista)))
            E.leyenda("alertas_municipio")
            E.leyenda("riesgo_f2")
            return
        fila = lista[elegido]
        if "focos_30d" not in fila:
            fila["focos_30d"] = None
        _situacion(sv, semana, fila)
        _historial(sv, fila)
        _incidentes(sv, fila)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Buscar municipio: %s", e)
        st.error(X["error"])
