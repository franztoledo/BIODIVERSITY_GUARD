"""Página «Ayuda»: los dos pronósticos, semáforo general, umbrales, glosario, colores, límites y uso responsable."""
import streamlit as st

import estilos as E
import paginas as P
import textos as T
from paginas.indicadores import cuadro
from paginas.que_hacer import esc, estilos, insignia, semana_actual, tabla


def _pedir_indicadores():
    st.session_state[P.CLAVE_PAGINA] = T.PAGINA_INDICADORES


def _semaforo(fichas):
    st.subheader(T.AY["semaforo_titulo"])
    st.write(T.AY["semaforo_intro"])
    filas = [[f"<b>{esc(T.NOMBRES[i])}</b>"] + [esc(fichas[i]["umbral"][e]) for e in ("verde", "ambar", "rojo")]
             for i in ("nivel_focos", "alertas_vs_capacidad", "deforestacion_deter")]
    nombre, *rangos = T.AY["semaforo_urgentes"]
    filas.append([f"<b>{esc(nombre)}</b>"] + [esc(x) for x in rangos])
    tabla(["Qué se mira", "Verde", "Ámbar", "Rojo"], filas)
    st.markdown(T.AY["semaforo_reglas"])


def _preguntas(servicio):
    """Preguntas frecuentes. El ejemplo sale de la semana elegida; Altamira va primero si cumple."""
    st.subheader(T.AY["preguntas_titulo"])
    st.markdown(f"**{T.AY['criticos_pregunta']}**")
    texto = T.AY["criticos"]
    top = servicio.top_prioridades(semana_actual(servicio), 50)
    ejemplos = top[(top["nivel"] == "Urgente") & top["clase_riesgo"].isin(["Bajo", "Moderado"])]
    if len(ejemplos):
        altamira = ejemplos[ejemplos["municipio"] == "Altamira"]
        r = (altamira if len(altamira) else ejemplos).iloc[0]
        texto += " " + T.AY["criticos_ejemplo"].format(municipio=r["municipio"], uf=r["uf"], clase=r["clase_riesgo"])
    st.write(texto)


def render(servicio):
    estilos()
    E.aplicar()
    st.header(T.AY["titulo"])
    E.que_veo("ayuda")
    fichas = P.fichas(servicio)
    p = servicio.parametros_control()

    st.subheader(T.AY["frentes_titulo"])
    st.markdown(T.AY["frentes"])
    st.write(T.COMBINAN)
    _preguntas(servicio)

    _semaforo(fichas)

    st.subheader(T.IN["cuadro_titulo"])
    st.caption(T.IN["cuadro_nota"])
    cuadro(fichas, corta=True)
    if P.en_menu(T.PAGINA_INDICADORES):
        st.button(T.AY["umbrales_boton"], on_click=_pedir_indicadores, key="ay_indicadores")

    st.subheader(T.AY["glosario_titulo"])
    tabla([T.AY["col_pantalla"], T.AY["col_significa"], T.AY["col_tecnico"]],
          [[f"<b>{esc(a)}</b>", esc(b), esc(c)] for a, b, c in T.AY["glosario"]])

    st.subheader(T.AY["colores_titulo"])
    st.write(T.AY["colores_nota"])
    tabla([T.AY["col_color"], T.AY["col_significa"], T.AY["col_hacer"]],
          [[insignia(e), esc(significa), esc(hacer)] for e, significa, hacer in T.AY["colores"]])

    st.subheader(T.AY["modelo_titulo"])
    st.markdown(T.AY["modelo"])
    st.caption(T.CM["ventanas"].format(alertas=p["ventana_alertas"], error=p["ventana_error"]))

    st.subheader(T.AY["limites_titulo"])
    capacidad = servicio.resumen_ejecutivo(servicio.ultima_semana())["capacidad"]
    st.markdown("\n".join(f"- {x.format(capacidad=capacidad)}" for x in T.AY["limites"]))

    st.subheader(T.AY["etica_titulo"])
    st.markdown("\n".join(f"- {x}" for x in T.AY["etica"]))
    try:
        st.info(servicio.estrategias()[0]["aviso"])
    except Exception:  # noqa: BLE001  la ayuda debe verse aunque falte el archivo de estrategias
        pass
    st.caption("Servicio en uso: " + servicio.__name__)
