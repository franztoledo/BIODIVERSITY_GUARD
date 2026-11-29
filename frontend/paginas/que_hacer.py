"""Página «Qué hacer»: acción de hoy, acciones por nivel, plan por estado y otras señales.

Define además los componentes visuales que comparten las páginas de este módulo (insignia, banner, tarjeta y tabla).
Solo consume el servicio; no lee archivos ni calcula indicadores.
"""
import html
import logging

import streamlit as st

import estilos as E
import textos as T

COLOR = {"verde": "#2E7D32", "ambar": "#B26A00", "rojo": "#B71C1C", "sin_dato": "#6B7280"}
FONDO = {"verde": "#EEF6EE", "ambar": "#FFF4E0", "rojo": "#FDECEC", "sin_dato": "#F3F4F6"}

_CSS = """<style>
.c2-banner {border-radius:10px; padding:16px 20px; margin:6px 0 16px 0; border:3px solid var(--c); border-left-width:12px;
            background:var(--f); color:#111827;}
.c2-banner .s {font-size:0.95rem; font-weight:700; color:var(--c); text-transform:uppercase;}
.c2-banner .g {font-size:1.45rem; font-weight:700; line-height:1.3; margin:2px 0 4px 0;}
.c2-banner .p {font-size:1.02rem;}
.c2-card {border-radius:10px; padding:14px 16px; border:1px solid #D9DEE4; border-top:6px solid var(--c); background:#FFFFFF;
          color:#111827; margin-bottom:12px;}
.c2-card.urgente {border:4px solid var(--c);}
.c2-card .h {font-weight:700; font-size:1.05rem; margin-bottom:6px;}
.c2-insignia {display:inline-block; padding:2px 10px; border-radius:12px; font-weight:700; font-size:0.85rem; white-space:nowrap;
              border:2px solid var(--c); background:var(--f); color:#111827;}
.c2-tabla {overflow-x:auto; margin:4px 0 16px 0;}
.c2-tabla table {width:100%; border-collapse:collapse; background:#FFFFFF; color:#111827; font-size:0.95rem;}
.c2-tabla th {text-align:left; background:#F3F4F6; padding:8px 10px; border:1px solid #D9DEE4;}
.c2-tabla td {padding:8px 10px; border:1px solid #D9DEE4; vertical-align:top;}
</style>"""


# ---------------------------------------------------------------- componentes
def estilos():
    st.markdown(_CSS, unsafe_allow_html=True)


def esc(v) -> str:
    return html.escape(str(v))


def _var(estado) -> str:
    e = estado if estado in COLOR else "sin_dato"
    return f"--c:{COLOR[e]};--f:{FONDO[e]}"


def insignia(estado, texto=None) -> str:
    e = estado if estado in COLOR else "sin_dato"
    return f"<span class='c2-insignia' style='{_var(e)}'>{esc(texto or T.ESTADO_PALABRA[e])}</span>"


def banner(estado, sobre, grande, detalle=""):
    st.markdown(f"<div class='c2-banner' style='{_var(estado)}'><div class='s'>{esc(sobre)}</div>"
                f"<div class='g'>{esc(grande)}</div><div class='p'>{esc(detalle)}</div></div>", unsafe_allow_html=True)


def tabla(columnas, filas):
    """Tabla HTML con ajuste de línea. Las celdas ya deben venir escapadas (esc o insignia)."""
    cab = "".join(f"<th>{esc(c)}</th>" for c in columnas)
    cuerpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>" for f in filas)
    st.markdown(f"<div class='c2-tabla'><table><thead><tr>{cab}</tr></thead><tbody>{cuerpo}</tbody></table></div>",
                unsafe_allow_html=True)


def semana_actual(servicio) -> str:
    """Semana elegida en la barra lateral (clave 'semana_sel' de app.py); si no hay, la última cargada."""
    s = st.session_state.get("semana_sel")
    return s if s in servicio.semanas_disponibles() else servicio.ultima_semana()


# ---------------------------------------------------------------- página
def _banner_hoy(servicio, semana, resumen, est):
    urg, ate = int(resumen["n_urgentes"]), int(resumen["n_alertas"]) - int(resumen["n_urgentes"])
    if int(resumen["n_alertas"]) == 0:
        banner("verde", T.QH["hoy"], T.QH["sin_alertas"], T.semana_larga(semana))
        return
    clave, color = ("urgente", "rojo") if urg else ("atencion", "ambar")
    detalle = T.QH["conteo"].format(urgentes=T.plural(urg, T.QH["urgente_uno"], T.QH["urgente_varios"]), atencion=ate)
    top = servicio.top_prioridades(semana, 3)
    if len(top):
        detalle += " " + T.QH["empezar"].format(lista=", ".join(f"{r.municipio} ({r.uf})" for r in top.itertuples()))
    banner(color, T.QH["hoy"], est[clave]["accion_inmediata"], detalle)


def _tabla_niveles(est):
    st.subheader(T.QH["tabla_titulo"])
    E.que_veo("que_hacer")
    filas = []
    for clave, color in [("urgente", "rojo"), ("atencion", "ambar"), ("normal", "verde"), ("sin_focos", "sin_dato")]:
        e = est.get(clave)
        if not e:
            continue
        # «Sin focos» va en gris y con su propio nombre
        filas.append([insignia(color, e["nivel"]), esc(e["situacion"]), f"<b>{esc(e['accion_inmediata'])}</b>", esc(e["accion_semana"]),
                      esc(e["quien_la_hace"]), esc(e["limite_del_dato"])])
    tabla([T.QH[k] for k in ("col_nivel", "col_cuando", "col_hoy", "col_semana", "col_quien", "col_limite")], filas)


def _plan(servicio, semana):
    st.subheader(T.QH["plan_titulo"])
    E.que_veo("plan_por_estado")
    p = servicio.plan_por_estado(semana)
    if p is None or len(p) == 0:
        st.info(T.QH["plan_vacio"])
        return
    st.caption(T.QH["plan_nota"])
    E.leyenda("plan_estado")
    filas = [[f"<b>{esc(r.estado_nombre)}</b> ({esc(r.uf)})", int(r.urgente), int(r.atencion), int(r.sin_alerta),
              insignia(r.estado) + " " + esc(r.accion_principal), esc(r.avisar_a)] for r in p.itertuples()]
    tabla([T.QH[k] for k in ("col_estado", "col_urgente", "col_atencion", "col_sin_alerta", "col_accion", "col_avisar")], filas)


def _senal(columna, titulo, estado, lectura, estrategia):
    cuerpo = f"<div class='h'>{esc(titulo)}</div>{insignia(estado)}<p>{esc(lectura)}</p>"
    if estado in ("ambar", "rojo") and estrategia:
        cuerpo += (f"<p><b>{esc(T.QH['senal_hacer'])}:</b> {esc(estrategia['accion_inmediata'])}<br>"
                   f"<b>{esc(T.QH['senal_semana'])}:</b> {esc(estrategia['accion_semana'])}<br>"
                   f"<b>{esc(T.QH['senal_quien'])}:</b> {esc(estrategia['quien_la_hace'])}</p>"
                   f"<p style='font-size:0.85rem'>{esc(estrategia['limite_del_dato'])}</p>")
    elif estado == "verde":
        cuerpo += f"<p>{esc(T.QH['senal_normal'])}</p>"
    clase = "c2-card urgente" if estado == "rojo" else "c2-card"
    columna.markdown(f"<div class='{clase}' style='{_var(estado)}'>{cuerpo}</div>", unsafe_allow_html=True)


def _senales(servicio, semana, est):
    st.subheader(T.QH["senales_titulo"])
    st.caption(T.QH["senales_nota"])
    E.que_veo("senales_contexto")
    kpis = {k["id"]: k for k in servicio.resumen_kpis(semana)}
    columnas = st.columns(2)
    for col, titulo, kpi, clave in [(columnas[0], T.QH["deforestacion"], "deforestacion_deter", "deforestacion"),
                                    (columnas[1], T.QH["aire"], "calidad_aire_pm25", "calidad_aire")]:
        k = kpis.get(kpi)
        if k:
            _senal(col, titulo, k["estado"], k.get("lectura") or T.QH["senal_sin_dato"], est.get(clave))
        else:
            _senal(col, titulo, "sin_dato", T.QH["senal_sin_dato"], None)


def render(servicio):
    from paginas.inicio import banner_capacidad  # import tardío: inicio no depende de esta página
    estilos()
    st.header(T.QH["titulo"])
    try:
        semana = semana_actual(servicio)
        st.caption(T.semana_larga(semana))
        estrategias = servicio.estrategias()
        est = {e["id"]: e for e in estrategias}
        resumen = servicio.resumen_ejecutivo(semana)
        # el servicio de ejemplo devuelve siempre la misma semana de muestra: se avisa
        if resumen.get("semana") != semana:
            st.caption(f"Datos de ejemplo de la {T.semana_corta(resumen['semana']).lower()}.")
        _banner_hoy(servicio, semana, resumen, est)
        E.aplicar()
        kpis = {k["id"]: k for k in servicio.resumen_kpis(resumen.get("semana", semana))}
        if banner_capacidad(servicio, kpis, resumen):
            if "sobre_capacidad" in est:
                e = est["sobre_capacidad"]
                st.markdown(f"**{T.QH['senal_hacer']}:** {e['accion_inmediata']} {e['accion_semana']}")
        else:
            st.caption(resumen["mensaje_capacidad"])
        _tabla_niveles(est)
        _plan(servicio, semana)
        _senales(servicio, semana, est)
        if estrategias:
            st.info(estrategias[0]["aviso"])
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("Qué hacer: %s", e)
        st.error(T.QH["error"])
