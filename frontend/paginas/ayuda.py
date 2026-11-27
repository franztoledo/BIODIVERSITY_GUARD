"""Página «Ayuda»: glosario, cómo leer los colores, límites declarados y uso responsable."""
import streamlit as st

import textos as T
from paginas.que_hacer import esc, estilos, insignia, tabla


def render(servicio):
    estilos()
    st.header(T.AY["titulo"])

    st.subheader(T.AY["glosario_titulo"])
    tabla([T.AY["col_pantalla"], T.AY["col_significa"], T.AY["col_tecnico"]],
          [[f"<b>{esc(a)}</b>", esc(b), esc(c)] for a, b, c in T.AY["glosario"]])

    st.subheader(T.AY["colores_titulo"])
    st.write(T.AY["colores_nota"])
    tabla([T.AY["col_color"], T.AY["col_significa"], T.AY["col_hacer"]],
          [[insignia(e), esc(significa), esc(hacer)] for e, significa, hacer in T.AY["colores"]])

    st.subheader(T.AY["modelo_titulo"])
    st.markdown(T.AY["modelo"])

    st.subheader(T.AY["limites_titulo"])
    st.markdown("\n".join(f"- {x}" for x in T.AY["limites"]))

    st.subheader(T.AY["etica_titulo"])
    st.markdown("\n".join(f"- {x}" for x in T.AY["etica"]))
    try:
        st.info("ℹ️ " + servicio.estrategias()[0]["aviso"])
    except Exception:  # noqa: BLE001  la ayuda debe verse aunque falte el archivo de estrategias
        pass
    st.caption("Servicio en uso: " + servicio.__name__)
