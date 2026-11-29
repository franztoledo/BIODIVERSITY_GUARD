"""Mapa y alertas: todos los municipios, con filtros y descarga de la lista de alertas."""
import streamlit as st

import estilos as E
import paginas as P
from paginas.inicio import AYUDA_MAPA, MODOS_MAPA, mapa

# un cartel «Qué estoy viendo» por cada modo del mapa, en el mismo orden que MODOS_MAPA
CARTELES = dict(zip(MODOS_MAPA, ["mapa_alertas", "mapa_focos_f1", "mapa_riesgo_f2"]))

F1_7, F1_30, F2 = "Focos esperados en 7 días (Frente 1)", "Focos esperados en 30 días (Frente 1)", "Riesgo de fuego (Frente 2)"
COLUMNAS = {"prioridad": "Orden de atención", "municipio": "Municipio", "uf": "Estado", "nivel": "Nivel",
            "focos_7d": F1_7, "clase_riesgo": F2, "accion": "Qué hacer", "por_que": "Por qué", "es_alerta": "Municipio en alerta",
            "focos_30d": F1_30, "prob_critico": "Posibilidad de riesgo crítico"}


def _para_leer(d):
    """Nombres de columna y valores como los lee una persona."""
    t = d[list(COLUMNAS)].copy()  # el orden de COLUMNAS es el orden en pantalla y en el CSV
    t["es_alerta"] = t["es_alerta"].map({True: "Sí", False: "No"})
    t["prob_critico"] = (t["prob_critico"] * 100).round(1)
    t["focos_7d"] = t["focos_7d"].round(1)
    t["focos_30d"] = t["focos_30d"].round(1)
    return t.rename(columns=COLUMNAS)


def _resumen_zona(sv, semana, uf, municipios):
    """Resumen del estado elegido: conteos y acción de plan_por_estado, focos del pronóstico de sus municipios."""
    plan = sv.plan_por_estado(semana)
    fila = plan[plan["uf"] == uf]
    if fila.empty:
        return
    r = fila.iloc[0]
    st.subheader(f"Resumen de la zona: {r['estado_nombre']}")
    E.tarjetas([
        E.tarjeta("Municipios en alerta", E.numero(r["n_alertas"]), None),
        E.tarjeta("Urgentes", E.numero(r["urgente"]), None),
        E.tarjeta("En atención", E.numero(r["atencion"]), None),
        E.tarjeta("Focos de calor esperados en 7 días", E.numero(municipios["focos_7d"].sum()), None),
    ])
    st.markdown(f"**Acción principal:** {r['accion_principal']}  \n**A quién avisar:** {r['avisar_a']}")


def mostrar(sv, semana):
    version = st.session_state.get("version_datos", "")
    st.markdown("<div class='bg-titular'>Mapa y alertas</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='bg-sub'>{E.semana_simple(semana)}</div>", unsafe_allow_html=True)
    d = P.municipios(sv, sv.__name__, semana, version)
    if d.empty:
        st.info("No hay pronóstico para esta semana.")
        return

    a, b, c = st.columns([1, 2, 1], vertical_alignment="bottom")
    uf = a.selectbox("Estado", ["Todos"] + sorted(d["uf"].dropna().unique()), key="mapa_uf")
    presentes = [n for n in E.ORDEN_NIVELES if n in set(d["nivel"])]
    niveles = b.multiselect("Nivel", presentes, key="mapa_nivel", placeholder="Todos los niveles")
    solo_alertas = c.toggle("Solo municipios en alerta", key="mapa_solo_alertas", help=AYUDA_MAPA)

    f = d
    if uf != "Todos":
        f = f[f["uf"] == uf]
    if niveles:
        f = f[f["nivel"].isin(niveles)]
    if solo_alertas:
        f = f[f["es_alerta"]]

    modo = st.radio("Colorear por", MODOS_MAPA, horizontal=True, key="mapa_modo")
    E.que_veo(CARTELES[modo])
    mapa(f, alto=620, centrar=uf != "Todos", modo=modo, semana_completa=d)
    if uf != "Todos":
        _resumen_zona(sv, semana, uf, d[d["uf"] == uf])

    alertas = f[f["es_alerta"]]
    st.subheader(f"{len(f):,} municipios en la selección, {len(alertas):,} en alerta")
    st.download_button(f"Descargar la lista de alertas ({len(alertas)}) en CSV",
                       _para_leer(alertas).to_csv(index=False).encode("utf-8-sig"),  # utf-8-sig: Excel lee bien las tildes
                       file_name=f"alertas_{semana}{'' if uf == 'Todos' else '_' + uf}.csv", mime="text/csv",
                       disabled=alertas.empty, type="primary",
                       help="Incluye los municipios en alerta que cumplen los filtros de arriba.")
    if f.empty:
        st.info("Ningún municipio cumple estos filtros.")
        return
    t = _para_leer(f)
    st.dataframe(
        t, hide_index=True, width="stretch", height=520,
        column_config={
            "Orden de atención": st.column_config.NumberColumn("Orden", width="small", help="1 es lo primero que se atiende."),
            "Qué hacer": st.column_config.TextColumn(width=340),
            "Por qué": st.column_config.TextColumn(width="large"),
            F1_7: st.column_config.NumberColumn(format="%.1f", help="Focos de calor esperados en 7 días."),
            F1_30: st.column_config.NumberColumn(format="%.1f", help="Focos de calor esperados en 30 días."),
            F2: st.column_config.TextColumn(help="Clase de riesgo de fuego: Bajo, Moderado, Alto o Crítico."),
            "Posibilidad de riesgo crítico": st.column_config.NumberColumn(format="%.1f %%"),
        })
    st.caption("Pase el cursor sobre una celda para leer el texto completo. Estas acciones son recomendaciones del equipo, "
               "no una norma oficial.")
