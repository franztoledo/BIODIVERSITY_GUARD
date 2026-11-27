"""Mapa y alertas: todos los municipios, con filtros y descarga de la lista de alertas."""
import streamlit as st

import estilos as E
import paginas as P
from paginas.inicio import AYUDA_MAPA, mapa

COLUMNAS = {"prioridad": "Orden de atención", "municipio": "Municipio", "uf": "Estado", "nivel": "Nivel",
            "accion": "Qué hacer", "por_que": "Por qué", "es_alerta": "Municipio en alerta",
            "focos_7d": "Focos de calor esperados en 7 días", "focos_30d": "Focos de calor esperados en 30 días",
            "clase_riesgo": "Riesgo de fuego", "prob_critico": "Posibilidad de riesgo crítico"}


def _para_leer(d):
    """Nombres de columna y valores como los lee una persona."""
    t = d[list(COLUMNAS)].copy()  # el orden de COLUMNAS es el orden en pantalla y en el CSV
    t["es_alerta"] = t["es_alerta"].map({True: "Sí", False: "No"})
    t["prob_critico"] = (t["prob_critico"] * 100).round(1)
    t["focos_7d"] = t["focos_7d"].round(1)
    t["focos_30d"] = t["focos_30d"].round(1)
    return t.rename(columns=COLUMNAS)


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
    niveles = b.multiselect("Nivel", presentes, key="mapa_nivel", format_func=E.icono_nivel,
                            placeholder="Todos los niveles")
    solo_alertas = c.toggle("Solo municipios en alerta", key="mapa_solo_alertas", help=AYUDA_MAPA)

    f = d
    if uf != "Todos":
        f = f[f["uf"] == uf]
    if niveles:
        f = f[f["nivel"].isin(niveles)]
    if solo_alertas:
        f = f[f["es_alerta"]]

    mapa(f, alto=620, centrar=uf != "Todos")

    alertas = f[f["es_alerta"]]
    st.subheader(f"{len(f):,} municipios en la selección, {len(alertas):,} en alerta")
    st.download_button(f"⬇️ Descargar la lista de alertas ({len(alertas)}) en CSV",
                       _para_leer(alertas).to_csv(index=False).encode("utf-8-sig"),  # utf-8-sig: Excel lee bien las tildes
                       file_name=f"alertas_{semana}{'' if uf == 'Todos' else '_' + uf}.csv", mime="text/csv",
                       disabled=alertas.empty, type="primary",
                       help="Incluye los municipios en alerta que cumplen los filtros de arriba.")
    if f.empty:
        st.info("Ningún municipio cumple estos filtros.")
        return
    t = _para_leer(f)
    t["Nivel"] = t["Nivel"].map(E.icono_nivel)
    st.dataframe(
        t, hide_index=True, width="stretch", height=520,
        column_config={
            "Orden de atención": st.column_config.NumberColumn("Orden", width="small", help="1 es lo primero que se atiende."),
            "Qué hacer": st.column_config.TextColumn(width=340),
            "Por qué": st.column_config.TextColumn(width="large"),
            "Focos de calor esperados en 7 días": st.column_config.NumberColumn("Focos en 7 días", format="%.1f",
                                                                               help="Focos de calor esperados en 7 días."),
            "Focos de calor esperados en 30 días": st.column_config.NumberColumn("Focos en 30 días", format="%.1f",
                                                                                help="Focos de calor esperados en 30 días."),
            "Posibilidad de riesgo crítico": st.column_config.NumberColumn(format="%.1f %%"),
        })
    st.caption("Pase el cursor sobre una celda para leer el texto completo. Estas acciones son recomendaciones del equipo, "
               "no una norma oficial.")
