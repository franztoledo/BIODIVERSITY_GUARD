"""Resumen semanal y mensual (perfil Gestión).

Las cifras de cada semana son las de resumen_ejecutivo (el servicio las junta en resumen_semanas). Aquí solo se agrupan
por mes, se comparan periodos y se dibuja. Las reglas están en textos_t2 y se explican en el cartel.
"""
import logging
from datetime import date
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import estilos as E
import textos_t2 as T2

X = T2.RS
ORDEN_ESTADO = {"sin_dato": 0, "verde": 1, "ambar": 2, "rojo": 3}  # el peor es el mayor
COLOR_ALERTAS, COLOR_FOCOS = "#1F5A8C", "#CC4C02"                  # el rojo queda solo para «Urgente»


# ---------------------------------------------------------------- reglas (sin pantalla: se prueban solas)
def peor_estado(estados) -> str:
    return max(estados, key=lambda e: ORDEN_ESTADO.get(e, 0), default="sin_dato")


def por_semana(semanas: pd.DataFrame) -> pd.DataFrame:
    """De la más antigua a la más reciente, con el cambio frente a la semana anterior guardada."""
    d = semanas.sort_values("semana").reset_index(drop=True)
    d["cambio_alertas"] = d["n_alertas"].diff()
    d["cambio_focos"] = d["focos_7d"].diff()
    return d


def por_mes(semanas: pd.DataFrame) -> pd.DataFrame:
    """Promedio y pico semanal de alertas, urgentes y atención; suma de focos y deforestación; peor semáforo.

    El cambio frente al mes anterior no se calcula si alguno de los dos meses está incompleto.
    """
    filas = []
    d = semanas.assign(mes=semanas["semana"].str[:7])
    for mes, g in d.groupby("mes"):
        fila = dict(mes=mes, semanas=len(g), incompleto=len(g) < T2.SEMANAS_MINIMAS_MES)
        for c in ("n_alertas", "n_urgentes", "n_atencion"):
            fila[c] = float(g[c].mean())
            fila[f"{c}_pico"] = int(g[c].max())
        fila["focos_7d"] = int(g["focos_7d"].sum())
        deter = pd.to_numeric(g["deter_ha"], errors="coerce")
        fila["deter_ha"] = None if deter.isna().all() else float(deter.sum())
        fila["estado_general"] = peor_estado(g["estado_general"])
        filas.append(fila)
    m = pd.DataFrame(filas)
    if m.empty:
        return m
    comparable = ~m["incompleto"] & ~m["incompleto"].shift(1, fill_value=True).astype(bool)
    m["cambio_alertas"] = m["n_alertas"].diff().where(comparable)
    m["cambio_focos"] = m["focos_7d"].diff().where(comparable)
    return m


def tendencia(valores) -> tuple[str, float, float] | None:
    """('sube' | 'baja' | 'estable', promedio reciente, promedio anterior) con las últimas semanas, o None si faltan."""
    n = T2.SEMANAS_TENDENCIA
    v = list(valores)[-n:]
    if len(v) < n:
        return None
    antes, ahora = sum(v[: n // 2]) / (n // 2), sum(v[n // 2:]) / (n - n // 2)
    margen = antes * T2.MARGEN_TENDENCIA_PCT / 100
    if ahora - antes > margen:
        return "sube", ahora, antes
    if antes - ahora > margen:
        return "baja", ahora, antes
    return "estable", ahora, antes


def frase_tendencia(semanas: pd.DataFrame) -> str:
    d = semanas.sort_values("semana")
    a, f = tendencia(d["n_alertas"]), tendencia(d["focos_7d"])
    if a is None:
        return X["tendencia_sin_datos"].format(n=T2.SEMANAS_TENDENCIA)
    return X["tendencia_frase"].format(n=T2.SEMANAS_TENDENCIA, alertas=X["tendencia"][a[0]], a_ahora=f"{a[1]:,.1f}",
                                       a_antes=f"{a[2]:,.1f}", focos=X["tendencia"][f[0]], f_ahora=f"{f[1]:,.0f}",
                                       f_antes=f"{f[2]:,.0f}")


def nombre_mes(mes: str) -> str:
    return f"{E.MESES[int(mes[5:7]) - 1].capitalize()} {mes[:4]}"


def nombre_semana(semana: str) -> str:
    d = date.fromisoformat(semana)
    return f"{d.day} de {E.MESES[d.month - 1]} de {d.year}"


def _cambio(valor, vacio: str, decimales=0) -> str:
    if valor is None or valor != valor:
        return vacio
    if round(valor, decimales) == 0:
        return X["sin_cambio"]
    return f"{valor:+,.{decimales}f}"


def cuadro(semanas: pd.DataFrame, modo: str) -> tuple[pd.DataFrame, list[str]]:
    """Cuadro tal como se muestra (texto), del periodo más reciente al más antiguo, y el estado de cada fila."""
    filas, estados = [], []
    if modo == X["mes"]:
        d = por_mes(semanas).iloc[::-1]
        for i, r in enumerate(d.itertuples()):
            sin = X["sin_anterior"] if i == len(d) - 1 else X["no_comparable"]
            nombre = f"{nombre_mes(r.mes)}, {X['semanas_mes'].format(n=r.semanas)}"
            filas.append({
                X["periodo"]: nombre + (f" ({X['incompleto']})" if r.incompleto else ""),
                X["alertas_mes"]: f"{r.n_alertas:,.1f} / {r.n_alertas_pico:,}",
                X["urgentes_mes"]: f"{r.n_urgentes:,.1f} / {r.n_urgentes_pico:,}",
                X["atencion_mes"]: f"{r.n_atencion:,.1f} / {r.n_atencion_pico:,}",
                X["focos"]: f"{r.focos_7d:,}",
                X["deter"]: E.numero(r.deter_ha),
                X["semaforo"]: E.ESTADOS[r.estado_general][0],
                X["cambio_alertas"]: _cambio(r.cambio_alertas, sin, 1),
                X["cambio_focos"]: _cambio(r.cambio_focos, sin),
            })
            estados.append(r.estado_general)
    else:
        d = por_semana(semanas).iloc[::-1]
        for r in d.itertuples():
            filas.append({
                X["periodo"]: nombre_semana(r.semana),
                X["alertas"]: f"{r.n_alertas:,}",
                X["urgentes"]: f"{r.n_urgentes:,}",
                X["atencion"]: f"{r.n_atencion:,}",
                X["focos"]: f"{r.focos_7d:,}",
                X["deter"]: E.numero(r.deter_ha),
                X["semaforo"]: E.ESTADOS[r.estado_general][0],
                X["cambio_alertas"]: _cambio(r.cambio_alertas, X["sin_anterior"]),
                X["cambio_focos"]: _cambio(r.cambio_focos, X["sin_anterior"]),
            })
            estados.append(r.estado_general)
    return pd.DataFrame(filas), estados


def incidentes_por_periodo(incidentes: pd.DataFrame, modo: str) -> pd.DataFrame:
    """Reportados y atendidos según la semana que se veía al reportar. Del periodo más reciente al más antiguo."""
    d = incidentes.dropna(subset=["semana_referencia"])
    if d.empty:
        return pd.DataFrame(columns=["periodo", "reportados", "atendidos"])
    clave = d["semana_referencia"].str[:7] if modo == X["mes"] else d["semana_referencia"]
    g = d.assign(periodo=clave, atendido=d["estado"] == "atendido").groupby("periodo").agg(
        reportados=("id", "size"), atendidos=("atendido", "sum")).reset_index()
    return g.sort_values("periodo", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------- pantalla
@st.cache_data(show_spinner="Preparando el resumen...")
def _semanas(_sv, nombre, version) -> pd.DataFrame:
    return _sv.resumen_semanas()


def _grafico(x, series, eje) -> go.Figure:
    f = go.Figure()
    for nombre, valores, color, linea in series:
        f.add_trace(go.Scatter(x=x, y=valores, name=nombre, mode="lines+markers", line=dict(color=color, dash=linea, width=2)))
    f.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
                    legend=dict(orientation="h", y=1.12), hovermode="x unified")
    f.update_xaxes(type="category", automargin=True, gridcolor="#F3F4F6")
    f.update_yaxes(title_text=eje, rangemode="tozero", gridcolor="#E5E7EB", automargin=True)
    return f


def _graficos(semanas, modo):
    if modo == X["mes"]:
        d = por_mes(semanas)
        x = [nombre_mes(m) + (f" ({X['incompleto']})" if i else "") for m, i in zip(d.mes, d.incompleto)]
        series = [(f"{X['alertas']}, {X['promedio']}", d.n_alertas.round(1), COLOR_ALERTAS, "solid"),
                  (f"{X['alertas']}, {X['pico']}", d.n_alertas_pico, COLOR_ALERTAS, "dot"),
                  (f"{X['urgentes']}, {X['promedio']}", d.n_urgentes.round(1), E.ESTADOS["rojo"][1], "solid"),
                  (f"{X['urgentes']}, {X['pico']}", d.n_urgentes_pico, E.ESTADOS["rojo"][1], "dot")]
        eje = X["eje_municipios_mes"]
    else:
        d = por_semana(semanas)
        x = [f"{s[8:10]}/{s[5:7]}/{s[2:4]}" for s in d.semana]
        series = [(X["alertas"], d.n_alertas, COLOR_ALERTAS, "solid"), (X["urgentes"], d.n_urgentes, E.ESTADOS["rojo"][1], "solid")]
        eje = X["eje_municipios"]
    st.subheader(X["grafico_alertas"])
    st.plotly_chart(_grafico(x, series, eje), width="stretch", key="rs_alertas", config={"displayModeBar": False})
    st.subheader(X["grafico_focos"])
    st.plotly_chart(_grafico(x, [(X["focos"], d.focos_7d, COLOR_FOCOS, "solid")], X["eje_focos"]), width="stretch",
                    key="rs_focos", config={"displayModeBar": False})


def _incidentes(sv, modo):
    """Bloque de avisos; se omite sin error si el servicio no los ofrece."""
    if not getattr(sv, "tipos_incidente", lambda: [])():
        return
    try:
        g = incidentes_por_periodo(sv.listar_incidentes(limite=None), modo)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Resumen: no se pudieron leer los incidentes")
        return
    st.subheader(X["incidentes_titulo"])
    st.caption(X["incidentes_nota"])
    if g.empty:
        st.info(X["incidentes_vacio"])
        return
    nombre = nombre_mes if modo == X["mes"] else nombre_semana
    E.tabla_html([X["periodo"], X["reportados"], X["atendidos"]],
                 [[escape(nombre(r.periodo)), f"{r.reportados:,}", f"{int(r.atendidos):,}"] for r in g.itertuples()],
                 numericas=(1, 2))


def mostrar(sv, semana):
    st.header(X["titulo"])
    modo = st.radio(X["ver_por"], [X["semana"], X["mes"]], horizontal=True, key="rs_modo")
    E.que_veo("resumen_mes" if modo == X["mes"] else "resumen")
    try:
        semanas = _semanas(sv, sv.__name__, st.session_state.get("version_datos", ""))
        if semanas.empty:
            st.info(X["sin_datos"])
            return
        E.banner("sin_dato", frase_tendencia(semanas))
        st.subheader(X["tabla"])
        E.leyenda("resumen")
        tabla, estados = cuadro(semanas, modo)
        columnas = list(tabla.columns)
        filas = [[E.chip(estado, valor) if c == X["semaforo"] else escape(str(valor)) for c, valor in zip(columnas, fila)]
                 for fila, estado in zip(tabla.itertuples(index=False, name=None), estados)]
        # solo las listas largas llevan barra de desplazamiento; las cortas se ven completas
        with st.container(height=520 if len(filas) > 12 else "content", border=False):
            E.tabla_html(columnas, filas, compacta=True)
        st.download_button(X["descargar"], tabla.to_csv(index=False).encode("utf-8-sig"),
                           X["archivo"].format(modo=modo.lower()), "text/csv", key="rs_csv")
        _graficos(semanas, modo)
        _incidentes(sv, modo)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Resumen: %s", e)
        st.error(X["error"])
