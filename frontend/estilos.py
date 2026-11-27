"""Estilos y piezas visuales reutilizables del dashboard.

Los cuatro estados (contrato 4.2) van siempre con texto e ícono, nunca solo con color.
Todas las funciones escapan el texto que reciben antes de ponerlo en HTML.
"""
from datetime import date, timedelta
from html import escape

import streamlit as st

# clave del servicio -> (palabra, ícono, color fuerte, fondo suave)
# Los colores fuertes tienen contraste suficiente con texto blanco y sobre fondo blanco.
ESTADOS = {
    "verde": ("Normal", "✅", "#1B6E2A", "#EEF7EF"),
    "ambar": ("Atención", "⚠️", "#8A5300", "#FFF6E5"),
    "rojo": ("Urgente", "🚨", "#B3141C", "#FDECEC"),
    "sin_dato": ("Sin dato", "❔", "#4B5563", "#F3F4F6"),
}
# nivel que ve el cliente -> estado de color. "Sin focos" es verde, con su propio texto.
ESTADO_DE_NIVEL = {"Urgente": "rojo", "Atención": "ambar", "Normal": "verde", "Sin focos": "verde", "Sin dato": "sin_dato"}
ORDEN_NIVELES = ["Urgente", "Atención", "Normal", "Sin focos", "Sin dato"]

# Colores del mapa
MAPA_URGENTE, MAPA_ATENCION, MAPA_RESTO, MAPA_BORDE = "#C8161D", "#F2A100", "#AEB6C0", "#4A0508"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]

_CSS = """<style>
.block-container {padding-top: 3.5rem; max-width: 1350px;}
.bg-titular {font-size: clamp(1.7rem, 3vw, 2.4rem); font-weight: 800; line-height: 1.2; color: #111827; margin: 0 0 6px 0;}
.bg-sub {font-size: 1.1rem; color: #374151; margin: 0 0 10px 0;}
.bg-semaforo {display: flex; align-items: center; gap: 18px; border: 3px solid var(--c); background: var(--f);
  border-radius: 14px; padding: 16px 22px; margin: 8px 0 14px 0; color: #111827;}
.bg-semaforo .ic {font-size: 3.2rem; line-height: 1;}
.bg-semaforo .pa {font-size: 2rem; font-weight: 800; color: var(--c); line-height: 1.15;}
.bg-semaforo .fr {font-size: 1.1rem;}
.bg-cifras {display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin: 6px 0 14px 0;}
.bg-tarjeta {border: 1px solid #D1D5DB; border-top: 6px solid var(--c); border-radius: 12px; background: #FFFFFF;
  padding: 14px 16px; color: #111827; min-width: 0;}
.bg-tarjeta.urgente {border: 4px solid var(--c); background: var(--f);}
.bg-tarjeta .ti {font-size: 1.05rem; font-weight: 700; color: #374151; min-height: 2.8em;}
.bg-tarjeta .va {font-size: 2.7rem; font-weight: 800; line-height: 1.15;}
.bg-tarjeta .chip {margin: 4px 0;}
.bg-tarjeta .de {font-size: 0.98rem; color: #374151; margin-top: 4px;}
.bg-chip {display: inline-block; white-space: nowrap; border: 2px solid var(--c); background: var(--f); color: var(--c);
  border-radius: 999px; padding: 1px 10px; font-size: 0.95rem; font-weight: 700;}
.bg-banner {display: flex; gap: 14px; align-items: flex-start; border-radius: 10px; border-left: 8px solid var(--c);
  background: var(--f); color: #111827; padding: 12px 18px; margin: 8px 0 14px 0; font-size: 1.08rem;}
.bg-banner.urgente {border: 4px solid var(--c);}
.bg-banner .ic {font-size: 1.7rem; line-height: 1.2;}
.bg-tabla-marco {overflow-x: auto;}
table.bg-tabla {width: 100%; border-collapse: collapse; font-size: 1.02rem; color: #111827; background: #FFFFFF;}
table.bg-tabla th {text-align: left; background: #1F2937; color: #FFFFFF; padding: 9px 10px; font-weight: 700;}
table.bg-tabla td {padding: 9px 10px; border-bottom: 1px solid #E5E7EB; vertical-align: top;}
table.bg-tabla td.num {text-align: right; font-variant-numeric: tabular-nums;}
table.bg-tabla tr.urgente td:first-child {border-left: 6px solid #B3141C;}
.bg-leyenda {display: flex; flex-wrap: wrap; gap: 18px; font-size: 1rem; color: #111827; margin: 2px 0 6px 0;}
.bg-leyenda i {display: inline-block; border-radius: 50%; margin-right: 6px; vertical-align: middle;}
</style>"""


def aplicar():
    """Inserta el CSS. Se llama una vez por ejecución, desde app.py."""
    st.markdown(_CSS, unsafe_allow_html=True)


def _datos(estado):
    return ESTADOS.get(estado, ESTADOS["sin_dato"])


def _vars(estado):
    _, _, color, fondo = _datos(estado)
    return f"--c:{color};--f:{fondo}"


def numero(v, decimales=0):
    """Número con coma de miles y punto decimal; 'Sin dato' si no hay valor."""
    if v is None or v != v:  # v != v detecta NaN
        return "Sin dato"
    return f"{v:,.{decimales}f}"


def chip(estado, texto=None):
    """Etiqueta con ícono y palabra del estado."""
    palabra, icono, _, _ = _datos(estado)
    return f"<span class='bg-chip' style='{_vars(estado)}'>{icono} {escape(texto or palabra)}</span>"


def chip_nivel(nivel):
    return chip(ESTADO_DE_NIVEL.get(nivel, "sin_dato"), nivel)


def icono_nivel(nivel):
    """'🚨 Urgente', para tablas que no admiten HTML."""
    return f"{_datos(ESTADO_DE_NIVEL.get(nivel, 'sin_dato'))[1]} {nivel}"


def semaforo(estado, frase, titulo="Situación general"):
    palabra, icono, _, _ = _datos(estado)
    st.markdown(f"<div class='bg-semaforo' style='{_vars(estado)}' role='status'><span class='ic'>{icono}</span>"
                f"<div><div class='fr'>{escape(titulo)}</div><div class='pa'>{palabra}</div>"
                f"<div class='fr'>{escape(frase)}</div></div></div>", unsafe_allow_html=True)


def tarjeta(titulo, valor, estado, detalle="", etiqueta=None):
    """Devuelve el HTML de una tarjeta con cifra grande. La urgente lleva borde grueso rojo.

    Con estado=None la tarjeta es informativa: tono neutro y sin etiqueta (no hay umbral que aplicar).
    """
    clase = "bg-tarjeta urgente" if estado == "rojo" else "bg-tarjeta"
    estilo = "--c:#6B7280;--f:#FFFFFF" if estado is None else _vars(estado)
    marca = "" if estado is None else f"<div class='chip'>{chip(estado, etiqueta)}</div>"
    return (f"<div class='{clase}' style='{estilo}'><div class='ti'>{escape(titulo)}</div>"
            f"<div class='va'>{escape(str(valor))}</div>{marca}<div class='de'>{escape(detalle)}</div></div>")


def tarjetas(lista_html):
    """Pone varias tarjetas en una cuadrícula que se acomoda al ancho."""
    st.markdown("<div class='bg-cifras'>" + "".join(lista_html) + "</div>", unsafe_allow_html=True)


def banner(estado, texto, titulo=None):
    _, icono, _, _ = _datos(estado)
    clase = "bg-banner urgente" if estado == "rojo" else "bg-banner"
    cabeza = f"<b>{escape(titulo)}</b><br>" if titulo else ""
    st.markdown(f"<div class='{clase}' style='{_vars(estado)}' role='alert'><span class='ic'>{icono}</span>"
                f"<div>{cabeza}{escape(texto)}</div></div>", unsafe_allow_html=True)


def tabla_html(encabezados, filas, clases_fila=None, numericas=()):
    """Tabla grande y legible. Las celdas llegan como HTML ya escapado por quien llama."""
    clases_fila = clases_fila or [""] * len(filas)
    cab = "".join(f"<th>{escape(h)}</th>" for h in encabezados)
    cuerpo = "".join(
        f"<tr class='{cl}'>" + "".join(f"<td class='{'num' if i in numericas else ''}'>{c}</td>" for i, c in enumerate(f)) + "</tr>"
        for f, cl in zip(filas, clases_fila))
    st.markdown(f"<div class='bg-tabla-marco'><table class='bg-tabla'><thead><tr>{cab}</tr></thead>"
                f"<tbody>{cuerpo}</tbody></table></div>", unsafe_allow_html=True)


def _dia_mes(d):
    return f"{d.day} de {MESES[d.month - 1]}"


def semana_simple(semana):
    """'2026-08-31' -> 'Semana del 31 de agosto al 6 de septiembre de 2026'."""
    ini = date.fromisoformat(str(semana)[:10])
    fin = ini + timedelta(days=6)
    if ini.year != fin.year:
        return f"Semana del {_dia_mes(ini)} de {ini.year} al {_dia_mes(fin)} de {fin.year}"
    desde = str(ini.day) if ini.month == fin.month else _dia_mes(ini)
    return f"Semana del {desde} al {_dia_mes(fin)} de {fin.year}"


def fecha_simple(texto):
    """'2026-11-12 12:50:15' -> '12 de noviembre de 2026'."""
    try:
        d = date.fromisoformat(str(texto)[:10])
    except ValueError:
        return str(texto)
    return f"{_dia_mes(d)} de {d.year}"
