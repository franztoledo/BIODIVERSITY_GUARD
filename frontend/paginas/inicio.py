"""Inicio: qué pasa esta semana y a quién atender primero."""
import logging
from html import escape

import numpy as np
import plotly.graph_objects as go
import streamlit as st

import estilos as E
import paginas as P
import textos as T
import textos_t2 as T2

# Se muestra al pasar por el signo de pregunta; aquí sí van los términos técnicos.
AYUDA_SEMAFORO = ("Lo deciden el nivel de focos (nivel_focos), los municipios en alerta frente a la capacidad de atención "
                  "(alertas_vs_capacidad), la deforestación reciente (DETER) y la presencia de municipios urgentes. Con un urgente "
                  "o más, como mínimo es ámbar. Es rojo si alguno de los tres indicadores está en rojo.")
AYUDA_MAPA = ("Municipio en alerta: el modelo espera un nivel de focos Muy elevado (regla de alerta con factor k). "
              "Urgente: además, el nivel observado ya es Muy elevado.")

# Modos de color del mapa
POR_ALERTAS, POR_FOCOS, POR_RIESGO = "Alertas", "Focos esperados a 7 días (F1)", "Riesgo de fuego (F2)"
MODOS_MAPA = [POR_ALERTAS, POR_FOCOS, POR_RIESGO]


def banner_capacidad(sv, kpis, r):
    """Aviso cuando las alertas superan la capacidad: ámbar o rojo según el estado del indicador. Devuelve True si lo dibujó."""
    estado = kpis.get("alertas_vs_capacidad", {}).get("estado")
    if estado not in ("ambar", "rojo"):
        return False
    rango = P.fichas(sv)["alertas_vs_capacidad"]["umbral"][estado]
    titulo = "Se supera la capacidad de respuesta" if estado == "ambar" else "Se supera con mucho la capacidad de respuesta"
    E.banner(estado, f"{r['mensaje_capacidad']} Rango {'ámbar' if estado == 'ambar' else 'rojo'}: {rango.lower()}.", titulo)
    return True


def _trazas_alertas(d):
    urgente = d["nivel"] == "Urgente"
    atencion = d["es_alerta"] & ~urgente
    return [("Resto de municipios", d[~urgente & ~atencion], dict(color=E.MAPA_RESTO, size=7, opacity=0.7), True),
            ("En atención", d[atencion], dict(color=E.MAPA_ATENCION, size=13, opacity=0.95), True),
            ("borde", d[urgente], dict(color=E.MAPA_BORDE, size=23, opacity=1.0), False),  # círculo oscuro debajo que hace de borde
            ("Urgente", d[urgente], dict(color=E.MAPA_URGENTE, size=17, opacity=1.0), True)]


def _sin_focos(d):
    """Municipios cuyo pronóstico a 7 días se muestra como 0.0."""
    return d["focos_7d"].round(1) <= 0


def _extremos_focos(d):
    """Menor y mayor número de focos esperados entre los municipios con focos, o None si ninguno tiene."""
    v = d.loc[~_sin_focos(d), "focos_7d"]
    return None if v.empty else (float(v.min()), float(v.max()))


def _trazas_focos(d, extremos):
    """Color por focos esperados; la escala es logarítmica porque pocos municipios concentran muchos focos."""
    g = d[~_sin_focos(d)].sort_values("focos_7d")
    menor, mayor = extremos or (0.0, 1.0)
    valores = np.log1p(g["focos_7d"].clip(lower=0))
    paso = 1 / (len(E.ESCALA_FOCOS) - 1)
    marker = dict(color=valores, colorscale=[[i * paso, c] for i, c in enumerate(E.ESCALA_FOCOS)], cmin=float(np.log1p(menor)),
                  cmax=float(np.log1p(max(mayor, menor + 0.1))), size=7 + 2 * valores, opacity=0.9)
    return [("Sin focos", d[_sin_focos(d)], dict(color=E.GRIS_SIN_FOCOS, size=7, opacity=0.7), True),
            ("Focos esperados", g, marker, True)]


def _trazas_riesgo(d):
    return [(c, d[d["clase_riesgo"] == c], dict(color=color, size=13 if c == "Crítico" else 9, opacity=0.9), True)
            for c, color in [(k, E.MAPA_CLASES[k]) for k in ("Sin dato", "Bajo", "Moderado", "Alto", "Crítico")]]


def _leyenda(d, modo, extremos):
    if modo == POR_ALERTAS:
        E.leyenda("alertas_municipio")
    elif modo == POR_RIESGO:
        E.leyenda("riesgo_f2", conteos=d["clase_riesgo"].value_counts().to_dict())
    else:
        E.leyenda("focos_f1", conteos={"sin_focos": int(_sin_focos(d).sum())}, extremos=extremos)


def mapa(d, alto=600, centrar=False, modo=POR_ALERTAS, semana_completa=None):
    """Mapa de municipios coloreado por alertas, por focos esperados (Frente 1) o por riesgo de fuego (Frente 2).

    semana_completa: todos los municipios de la semana, para que la escala de focos no cambie al filtrar.
    """
    d = d.dropna(subset=["lat", "lon"])
    if d.empty:
        st.info("No hay municipios para dibujar en el mapa con esta selección.")
        return
    extremos = _extremos_focos(d if semana_completa is None else semana_completa)
    if modo == POR_FOCOS:
        grupos = _trazas_focos(d, extremos)
    else:
        grupos = (_trazas_alertas if modo == POR_ALERTAS else _trazas_riesgo)(d)
    f = go.Figure()
    for nombre, g, marker, visible in grupos:
        if g.empty:
            continue
        datos = g[["municipio", "uf", "nivel", "focos_7d", "accion", "clase_riesgo"]].to_numpy()
        f.add_trace(go.Scattermap(
            lat=g["lat"], lon=g["lon"], mode="markers", name=nombre, showlegend=False, marker=marker, customdata=datos,
            hovertemplate=None if not visible else
            "<b>%{customdata[0]} (%{customdata[1]})</b><br>%{customdata[2]}<br>"
            "Focos de calor esperados en 7 días: %{customdata[3]:.1f}<br>Riesgo de fuego: %{customdata[5]}<br>"
            "%{customdata[4]}<extra></extra>",
            hoverinfo="skip" if not visible else None))
    if centrar:
        centro = dict(lat=float(d["lat"].mean()), lon=float(d["lon"].mean()))
        extension = max(float(d["lat"].max() - d["lat"].min()), float(d["lon"].max() - d["lon"].min()))
        zoom = 3.4 if extension > 20 else 4.3 if extension > 10 else 5.2
    else:
        centro, zoom = dict(lat=-6.5, lon=-57.0), 3.7
    f.update_layout(map=dict(style="carto-positron", center=centro, zoom=zoom), height=alto,
                    margin=dict(t=0, b=0, l=0, r=0), hoverlabel=dict(font_size=15))
    _leyenda(d, modo, extremos)
    st.plotly_chart(f, width="stretch", config={"scrollZoom": False, "displaylogo": False})


def _dos_pronosticos(r, semana_anterior_texto):
    def tarjeta(titulo, pares, detalle):
        cifras = "".join(f"<div><div class='va'>{escape(v)}</div><div class='et'>{escape(t)}</div></div>" for v, t in pares)
        return (f"<div class='bg-tarjeta' style='--c:#1F5A8C'><div class='ti'>{escape(titulo)}</div>"
                f"<div class='bg-par'>{cifras}</div><div class='de'>{escape(detalle)}</div></div>")

    sin = r.get("n_riesgo_sin_dato", 0)
    st.subheader("Los dos pronósticos")
    E.tarjetas([
        tarjeta(T.FRENTE1, [(E.numero(r["focos_7d_total"]), "focos de calor en 7 días"),
                            (E.numero(r["focos_30d_total"]), "focos de calor en 30 días")], semana_anterior_texto),
        tarjeta(T.FRENTE2, [(E.numero(r["n_riesgo_critico"]), "municipios en riesgo Crítico"),
                            (E.numero(r["n_riesgo_alto"]), "municipios en riesgo Alto")],
                "Clase de riesgo de fuego por municipio." + (f" {sin} municipios sin dato." if sin else "")),
    ])


def _cifras(r):
    urg = r["n_urgentes"]
    ate = r.get("n_atencion", r["n_alertas"] - urg)
    defo = r["deforestacion"]
    valor_defo = "Sin dato" if defo["valor"] is None else f"{E.numero(defo['valor'])} ha"
    E.tarjetas([
        E.tarjeta("Municipios urgentes", urg, "rojo" if urg else "verde", "Actuar hoy." if urg else "Ninguno esta semana."),
        E.tarjeta("Municipios en atención", ate, "ambar" if ate else "verde",
                  "En alerta, sin ser urgentes. Vigilar a diario." if ate else "Ninguno esta semana."),
        E.tarjeta("Deforestación reciente (satélite DETER)", valor_defo, defo["estado"],
                  "Superficie observada en la semana. No es un pronóstico."),
    ])


def _aparte(sv, semana, kpis):
    """Señales y confianza del modelo: se muestran con su color, pero no deciden el semáforo general."""
    st.subheader("Señales de contexto")
    st.caption("Se muestran aparte: no deciden el semáforo general.")
    ids = dict(T.GRUPOS)["Señales de contexto"]
    E.tarjetas([E.tarjeta(T.NOMBRES[i], E.valor_kpi(i, kpis[i]["valor"]), kpis[i]["estado"], kpis[i]["lectura"])
                for i in ids if i in kpis])
    c = sv.confianza_modelo(semana)
    st.markdown("**Confianza del modelo** (también va aparte): " + E.chip(c["estado"], c["titulo"]) + " " + escape(c["mensaje"]),
                unsafe_allow_html=True)


def _dif_focos(r):
    dif = (r.get("cambio_vs_semana_anterior") or {}).get("focos_7d_total")
    if dif is None:
        return "Sin semana anterior para comparar."
    if dif == 0:
        return "Igual que la semana anterior en el pronóstico a 7 días."
    return f"A 7 días, {abs(dif):,} {'más' if dif > 0 else 'menos'} que la semana anterior."


def _atender_primero(sv, semana):
    st.subheader("Atender primero")
    E.que_veo("atender_primero")
    top = sv.top_prioridades(semana, 10)
    if top.empty:
        st.info("No hay municipios para esta semana.")
        return
    filas, clases = [], []
    for r in top.itertuples():
        riesgo = E.chip_riesgo(r.clase_riesgo)
        filas.append([f"<b>{r.prioridad}</b>", f"<b>{escape(r.municipio)}</b> ({escape(r.uf)})", E.chip_nivel(r.nivel),
                      E.numero(r.focos_7d), riesgo, escape(r.accion)])
        clases.append("urgente" if r.nivel == "Urgente" else "")
    E.tabla_html(["Orden", "Municipio", "Nivel", "Focos esperados en 7 días", "Riesgo de fuego", "Qué hacer"],
                 filas, clases, numericas=(0, 3))
    with st.expander("¿Por qué están en esta lista?"):
        for r in top.itertuples():
            st.markdown(f"**{r.prioridad}. {r.municipio} ({r.uf}).** {r.por_que}")


def _linea_incidentes(sv):
    """Una línea con los avisos sin atender, solo si el perfil tiene la página «Reportar un incidente» en su menú."""
    if not P.en_menu(T2.PAGINA_INCIDENTES):
        return
    try:
        n = sv.contar_incidentes_abiertos()
    except Exception:  # noqa: BLE001  Inicio no debe fallar por los avisos
        logging.getLogger(__name__).exception("No se pudieron contar los incidentes")
        return
    if n and st.button((T2.IC["inicio_uno"] if n == 1 else T2.IC["inicio_varios"]).format(n=n), type="tertiary",
                       key="ir_incidentes", icon=":material/campaign:"):
        st.session_state[P.CLAVE_PAGINA] = T2.PAGINA_INCIDENTES
        st.rerun()


def mostrar(sv, semana):
    version = st.session_state.get("version_datos", "")
    r = P.resumen_de_semana(sv, sv.__name__, semana, version)
    kpis = {k["id"]: k for k in sv.resumen_kpis(r.get("semana", semana))}

    st.markdown(f"<div class='bg-titular'>{escape(r['titular'])}</div>", unsafe_allow_html=True)
    texto_cambio = (r.get("cambio_vs_semana_anterior") or {}).get("texto", "")
    st.markdown(f"<div class='bg-sub'>{escape(E.semana_simple(r.get('semana', semana)))}. {escape(texto_cambio)}</div>",
                unsafe_allow_html=True)
    _linea_incidentes(sv)

    con_banner = banner_capacidad(sv, kpis, r)

    E.que_veo("inicio")
    frase = r.get("frase_estado", "")
    palabra = E.ESTADOS.get(r["estado_general"], E.ESTADOS["sin_dato"])[0]
    frase = frase.removeprefix(f"{palabra}: ")
    E.semaforo(r["estado_general"], frase[:1].upper() + frase[1:], "Semáforo general de la semana")
    st.caption("¿Qué resume el semáforo?", help=AYUDA_SEMAFORO)

    _cifras(r)
    if not con_banner:
        st.caption(r["mensaje_capacidad"], help="La capacidad de atención es un supuesto del equipo, no un dato oficial.")
    _dos_pronosticos(r, _dif_focos(r))
    _aparte(sv, r.get("semana", semana), kpis)

    st.subheader("Dónde están las alertas", help=AYUDA_MAPA)
    d = P.municipios(sv, sv.__name__, semana, version)
    if d.empty:
        st.info("No hay pronóstico para esta semana.")
        return
    mapa(d)
    _atender_primero(sv, semana)
