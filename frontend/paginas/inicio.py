"""Inicio: qué pasa esta semana y a quién atender primero."""
from html import escape

import plotly.graph_objects as go
import streamlit as st

import estilos as E
import paginas as P

# Se muestra al pasar por el signo de pregunta; aquí sí van los términos técnicos.
AYUDA_SEMAFORO = ("Resume tres indicadores: municipios en alerta frente a la capacidad de atención (alertas_vs_capacidad), "
                  "nivel de focos (nivel_focos) y deforestación reciente (DETER). Se muestra el peor de los tres.")
AYUDA_MAPA = ("Municipio en alerta: el modelo espera un nivel de focos Muy elevado (regla de alerta con factor k). "
              "Urgente: además, el nivel observado ya es Muy elevado.")


def mapa(d, alto=600, centrar=False):
    """Mapa con los urgentes grandes, rojos y con borde, los demás en alerta en ámbar y el resto en gris suave."""
    d = d.dropna(subset=["lat", "lon"])
    if d.empty:
        st.info("No hay municipios para dibujar en el mapa con esta selección.")
        return
    urgente = d["nivel"] == "Urgente"
    atencion = d["es_alerta"] & ~urgente
    grupos = [("Resto de municipios", d[~urgente & ~atencion], E.MAPA_RESTO, 7, 0.7, True),
              ("En atención", d[atencion], E.MAPA_ATENCION, 13, 0.95, True),
              ("borde", d[urgente], E.MAPA_BORDE, 23, 1.0, False),  # círculo oscuro debajo que hace de borde
              ("Urgente", d[urgente], E.MAPA_URGENTE, 17, 1.0, True)]
    f = go.Figure()
    for nombre, g, color, tam, opacidad, visible in grupos:
        if g.empty:
            continue
        datos = g[["municipio", "uf", "nivel", "focos_7d", "accion"]].to_numpy()
        f.add_trace(go.Scattermap(
            lat=g["lat"], lon=g["lon"], mode="markers", name=nombre, showlegend=False,
            marker=dict(size=tam, color=color, opacity=opacidad), customdata=datos,
            hovertemplate=None if not visible else
            "<b>%{customdata[0]} (%{customdata[1]})</b><br>%{customdata[2]}<br>"
            "Focos de calor esperados en 7 días: %{customdata[3]:.1f}<br>%{customdata[4]}<extra></extra>",
            hoverinfo="skip" if not visible else None))
    if centrar:
        centro = dict(lat=float(d["lat"].mean()), lon=float(d["lon"].mean()))
        extension = max(float(d["lat"].max() - d["lat"].min()), float(d["lon"].max() - d["lon"].min()))
        zoom = 3.4 if extension > 20 else 4.3 if extension > 10 else 5.2
    else:
        centro, zoom = dict(lat=-6.5, lon=-57.0), 3.7
    f.update_layout(map=dict(style="carto-positron", center=centro, zoom=zoom), height=alto,
                    margin=dict(t=0, b=0, l=0, r=0), hoverlabel=dict(font_size=15))
    punto = ("<span><i style='width:{t}px;height:{t}px;background:{c};{b}'></i>{n}</span>").format
    st.markdown("<div class='bg-leyenda'>"
                + punto(t=18, c=E.MAPA_URGENTE, b=f"border:3px solid {E.MAPA_BORDE}", n="🚨 Urgente (grande, rojo con borde)")
                + punto(t=13, c=E.MAPA_ATENCION, b="", n="⚠️ En atención (ámbar)")
                + punto(t=9, c=E.MAPA_RESTO, b="", n="Resto de municipios (gris)")
                + "</div>", unsafe_allow_html=True)
    st.plotly_chart(f, width="stretch", config={"scrollZoom": False, "displaylogo": False})


def _cifras(r):
    cambio = r.get("cambio_vs_semana_anterior") or {}
    urg = r["n_urgentes"]
    ate = r.get("n_atencion", r["n_alertas"] - urg)
    dif = cambio.get("focos_7d_total")
    if dif is None:
        det_focos = "Sin semana anterior para comparar."
    elif dif == 0:
        det_focos = "Igual que la semana anterior."
    else:
        det_focos = f"{abs(dif):,} {'más' if dif > 0 else 'menos'} que la semana anterior."
    defo = r["deforestacion"]
    valor_defo = "Sin dato" if defo["valor"] is None else f"{E.numero(defo['valor'])} ha"
    E.tarjetas([
        E.tarjeta("Municipios urgentes", urg, "rojo" if urg else "verde", "Actuar hoy." if urg else "Ninguno esta semana."),
        E.tarjeta("Municipios en atención", ate, "ambar" if ate else "verde",
                  "En alerta, sin ser urgentes. Vigilar a diario." if ate else "Ninguno esta semana."),
        E.tarjeta("Focos de calor esperados en 7 días", E.numero(r["focos_7d_total"]), None, det_focos),
        E.tarjeta("Deforestación reciente (satélite DETER)", valor_defo, defo["estado"],
                  "Superficie observada en la semana. No es un pronóstico."),
    ])


def _atender_primero(sv, semana):
    st.subheader("Atender primero")
    top = sv.top_prioridades(semana, 10)
    if top.empty:
        st.info("No hay municipios para esta semana.")
        return
    filas, clases = [], []
    for r in top.itertuples():
        riesgo = E.chip("rojo", "Crítico") if r.clase_riesgo == "Crítico" else escape(str(r.clase_riesgo))
        filas.append([f"<b>{r.prioridad}</b>", f"<b>{escape(r.municipio)}</b> ({escape(r.uf)})", E.chip_nivel(r.nivel),
                      E.numero(r.focos_7d), riesgo, escape(r.accion)])
        clases.append("urgente" if r.nivel == "Urgente" else "")
    E.tabla_html(["Orden", "Municipio", "Nivel", "Focos esperados en 7 días", "Riesgo de fuego", "Qué hacer"],
                 filas, clases, numericas=(0, 3))
    with st.expander("¿Por qué están en esta lista?"):
        for r in top.itertuples():
            st.markdown(f"**{r.prioridad}. {r.municipio} ({r.uf}).** {r.por_que}")


def mostrar(sv, semana):
    version = st.session_state.get("version_datos", "")
    r = P.resumen(sv, sv.__name__, semana, version)

    st.markdown(f"<div class='bg-titular'>{escape(r['titular'])}</div>", unsafe_allow_html=True)
    texto_cambio = (r.get("cambio_vs_semana_anterior") or {}).get("texto", "")
    st.markdown(f"<div class='bg-sub'>{escape(E.semana_simple(r.get('semana', semana)))}. {escape(texto_cambio)}</div>",
                unsafe_allow_html=True)

    if r["n_alertas"] > r["capacidad"]:
        E.banner("rojo", r["mensaje_capacidad"], "Se supera la capacidad de respuesta")

    frase = r.get("frase_estado", "")
    palabra = E.ESTADOS.get(r["estado_general"], E.ESTADOS["sin_dato"])[0]
    frase = frase.removeprefix(f"{palabra}: ")
    E.semaforo(r["estado_general"], frase[:1].upper() + frase[1:], "Semáforo general de la semana")
    st.caption("¿Qué resume el semáforo?", help=AYUDA_SEMAFORO)

    _cifras(r)
    if r["n_alertas"] <= r["capacidad"]:
        st.caption(r["mensaje_capacidad"], help="La capacidad de atención es un supuesto del equipo, no un dato oficial.")

    st.subheader("Dónde están las alertas", help=AYUDA_MAPA)
    d = P.municipios(sv, sv.__name__, semana, version)
    if d.empty:
        st.info("No hay pronóstico para esta semana.")
        return
    mapa(d)
    _atender_primero(sv, semana)
