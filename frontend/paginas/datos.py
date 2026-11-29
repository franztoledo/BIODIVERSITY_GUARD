"""Página «Datos y carga»: revisar un CSV semanal, guardarlo, calcular alertas y ver el historial.

Toda lectura y escritura pasa por el servicio: validar_semana, ingestar_y_predecir, simular_siguiente_semana,
reemplazar_ultima_semana, resumen_post_ingesta, info_base e historial_ingestas.
"""
import logging
from datetime import datetime

import pandas as pd
import streamlit as st

import estilos as E
import paginas as P
import textos as T
from conexion import semana_ejemplo
from paginas.que_hacer import banner, esc, estilos, tabla

_LOG = logging.getLogger(__name__)
_RESULTADO = "c2_resultado"      # resultado de la última operación
_RECHAZOS = "c2_rechazos"        # archivos rechazados en la revisión (no se guardan en la base)
_SERIE = "c2_serie_archivo"      # cambia para vaciar los cargadores de archivo
_FILAS_VISIBLES = 8


# ---------------------------------------------------------------- reemplazo
def _reemplazar(servicio, contenido, nombre) -> dict:
    if hasattr(servicio, "reemplazar_ultima_semana"):
        return servicio.reemplazar_ultima_semana(contenido, nombre)
    if "stub" in servicio.__name__:
        # TODO(C2): stub local temporal. Quitar cuando servicio_stub.py tenga reemplazar_ultima_semana. No guarda nada.
        semana = servicio.ultima_semana()
        return dict(ok=True, mensaje=T.DC["reemplazar_ejemplo"], semana=semana, n_alertas=0, solo_ejemplo=True)
    return dict(ok=False, mensaje=T.DC["reemplazar_no_disponible"], semana=None, n_alertas=0)


# ---------------------------------------------------------------- navegación
def _ir(pagina, semana):
    """Se ejecuta como callback: antes de que app.py vuelva a crear los controles de la barra lateral."""
    st.session_state["pagina"] = pagina
    st.session_state["semana_sel"] = semana


# ---------------------------------------------------------------- estado de la base
def _fecha(texto) -> str:
    try:
        d = datetime.fromisoformat(str(texto))
    except ValueError:
        return str(texto)
    return f"{T.dia_mes(d.date())} de {d.year}, {d:%H:%M}"


def _estado_base(servicio):
    try:
        i = servicio.info_base()
        ult = i.get("ultima_ingesta")
        carga = f"{_fecha(ult['fecha'])} ({ult['estado']})" if ult else T.DC["sin_carga"]
        reg = i.get("registros", {})
        st.markdown(T.DC["base"].format(
            motor=i["motor"], observaciones=f"{reg.get('observaciones_semanales', 0):,}",
            predicciones=f"{reg.get('predicciones', 0):,}", carga=carga, version=i.get("version_modelo", T.SIN_DATO)))
        with st.expander(T.DC["base_detalle"]):
            tabla(["Tabla", "Registros"], [[esc(k), f"{v:,}"] for k, v in reg.items()])
    except Exception as e:  # noqa: BLE001
        _LOG.exception("info_base: %s", e)
        st.warning(T.DC["base_error"])


# ---------------------------------------------------------------- revisión
def _clase_chequeo(mensaje: str) -> str:
    """Título simple del chequeo según el texto del mensaje del servicio. El orden importa."""
    m = mensaje.lower()
    reglas = [("otro", ("no se pudo leer",)),
              ("columnas", ("columnas faltantes", "faltan columnas", "columnas obligatorias presentes")),
              ("numeros", ("numéric", "numeric", "nulos", "rango", "negativ", "num_incendios")),
              ("municipios", ("municipio",)), ("semana", ("semana", "lunes"))]
    return next((clave for clave, palabras in reglas if any(p in m for p in palabras)), "otro")


def _mostrar_chequeos(mensajes):
    for m in mensajes:
        prefijo, _, resto = m.partition(": ")
        if prefijo not in ("OK", "AVISO", "ERROR"):
            prefijo, resto = "OK", m
        frase = resto[:1].upper() + resto[1:]
        texto = f"**{T.DC['chequeos'][_clase_chequeo(m)]}.** {frase}"
        if prefijo == "ERROR":
            st.error("Error. " + texto)
        elif prefijo == "AVISO":
            st.warning("Aviso. " + texto)
        else:
            st.success("Correcto. " + texto)


def _anotar_rechazo(contenido, nombre, mensajes):
    """Guarda en la sesión, una sola vez por archivo, los rechazos de la revisión."""
    lista = st.session_state.setdefault(_RECHAZOS, [])
    huella = (nombre, hash(contenido))
    if all(r["huella"] != huella for r in lista):
        motivo = " ".join(m.partition(": ")[2] for m in mensajes if m.startswith("ERROR"))
        lista.append(dict(huella=huella, momento=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), nombre=nombre, motivo=motivo))


# ---------------------------------------------------------------- operaciones
def _ejecutar(servicio, operacion, titulo_progreso, tipo="carga"):
    """Corre una escritura con indicador de progreso, limpia las cachés y vuelve a dibujar la página."""
    with st.status(titulo_progreso, expanded=False) as estado:
        try:
            r = operacion()
        except Exception as e:  # noqa: BLE001
            _LOG.exception("escritura: %s", e)
            r = dict(ok=False, mensaje=str(e), semana=None, n_alertas=0)
        estado.update(label=T.DC["progreso_listo" if r.get("ok") else "progreso_fallo"],
                      state="complete" if r.get("ok") else "error")
    resultado = dict(r, tipo=tipo)
    if r.get("ok"):
        st.cache_data.clear()  # al reemplazar, la fecha de la última semana no cambia pero sus datos sí
        if not r.get("solo_ejemplo"):
            try:
                resultado["resumen"] = servicio.resumen_post_ingesta(r["semana"])
            except Exception as e:  # noqa: BLE001
                _LOG.exception("resumen_post_ingesta: %s", e)
    st.session_state[_RESULTADO] = resultado
    st.session_state[_SERIE] = st.session_state.get(_SERIE, 0) + 1
    st.rerun()


def _tarjeta_resultado():
    r = st.session_state.get(_RESULTADO)
    if not r:
        return
    if not r.get("ok"):
        st.error(T.DC["fallo"].format(mensaje=r.get("mensaje", "")))
        return
    if r.get("solo_ejemplo"):
        st.info(r["mensaje"])
        return
    res = r.get("resumen")
    if not res:
        st.success(r.get("mensaje", ""))
        semana = r["semana"]
    else:
        semana = r["semana"]
        n, u = int(res["n_alertas"]), int(res["n_urgentes"])
        plantilla = T.DC["reemplazada" if r.get("tipo") == "reemplazo" else "cargada"]
        frase = plantilla.format(semana=T.semana_corta(semana),
                                 alertas=T.plural(n, T.DC["municipio_uno"], T.DC["municipio_varios"]),
                                 urgentes=T.plural(u, T.DC["urgente_uno"], T.DC["urgente_varios"]))
        banner("rojo" if u else "ambar" if n else "verde", T.semana_larga(semana), frase, res.get("titular", ""))
        cambio = res.get("cambio_estado_modelo")
        if cambio:
            st.warning(T.DC["cambio_modelo"].format(texto=cambio["texto"]))
    a, b, _ = st.columns([1, 1, 3])
    if P.en_menu(T.PAGINA_TRAS_VER_ALERTAS):
        a.button(T.DC["ver_alertas"], type="primary", width="stretch", key="c2_ver_alertas",
                 on_click=_ir, args=(T.PAGINA_TRAS_VER_ALERTAS, semana))
    if P.en_menu(T.PAGINA_TRAS_QUE_HACER):
        b.button(T.DC["que_hacer"], width="stretch", key="c2_que_hacer",
                 on_click=_ir, args=(T.PAGINA_TRAS_QUE_HACER, semana))


def _rango(c: dict) -> str:
    if c["columna"] in T.DC["rango_columna"]:
        return T.DC["rango_columna"][c["columna"]]
    if c["minimo"] is not None:
        return T.DC["rango_entre"].format(minimo=c["minimo"], maximo=c["maximo"])
    return T.DC["rango_no_negativo" if c["no_negativa"] else "rango_libre"]


def filas_columnas(especificacion: list[dict]) -> list[list[str]]:
    """Una fila por columna del CSV: nombre, significado, tipo, rango válido y si es obligatoria."""
    return [[c["columna"], T.DICCIONARIO.get(c["columna"], T.DC["sin_descripcion"]), T.DC["tipos"][c["tipo"]], _rango(c),
             T.DC["obligatoria_llena" if c["sin_vacios"] else "obligatoria_vacia"]] for c in especificacion]


def _guia(servicio, ultima):
    """Antes del selector de archivo: qué se espera, plantilla, ejemplo, columnas y reglas."""
    esperada = T.semana_siguiente(ultima)
    municipios = (servicio.info_base().get("registros") or {}).get("municipios", T.SIN_DATO)
    municipios = f"{municipios:,}" if isinstance(municipios, int) else municipios
    st.write(T.DC["instrucciones"].format(municipios=municipios, iso=esperada,
                                          semana=T.semana_larga(esperada).replace("Semana", "semana", 1)))
    a, b = st.columns(2)
    if hasattr(servicio, "plantilla_csv"):
        nombre, contenido = servicio.plantilla_csv()
        a.download_button(T.DC["plantilla"], contenido, file_name=nombre, mime="text/csv", help=T.DC["plantilla_ayuda"],
                          key="c2_plantilla")
    ej = semana_ejemplo(servicio)
    if ej:
        b.download_button(T.DC["descargar"], ej[1], file_name=ej[0], mime="text/csv", help=T.DC["descargar_ayuda"],
                          key="c2_ejemplo")
        if esperada not in ej[0]:
            b.caption(T.DC["descargar_pasada"])
    else:
        b.caption(T.DC["sin_ejemplo"])
    if hasattr(servicio, "especificacion_columnas"):
        with st.expander(T.DC["columnas_titulo"], expanded=False):
            st.caption(T.DC["columnas_nota"])
            tabla(T.DC["columnas"], [[esc(x) for x in f] for f in filas_columnas(servicio.especificacion_columnas())])
    st.markdown(f"**{T.DC['reglas_titulo']}**\n\n" + "\n".join(f"- {r.format(municipios=municipios)}" for r in T.DC["reglas"]))


def _subir(servicio, ultima):
    st.subheader(T.DC["paso1"])
    _guia(servicio, ultima)
    serie = st.session_state.get(_SERIE, 0)
    archivo = st.file_uploader(T.DC["subir"], type=["csv"], key=f"c2_archivo_{serie}")
    st.caption(T.DC["revision_titulo"])
    E.leyenda("carga")
    if archivo is None:
        return
    contenido = archivo.getvalue()
    st.subheader(T.DC["paso2"])
    try:
        v = servicio.validar_semana(contenido, archivo.name)
    except Exception as e:  # noqa: BLE001
        _LOG.exception("validar_semana: %s", e)
        v = dict(ok=False, mensajes=[f"ERROR: no se pudo revisar el archivo ({e})."])
    _mostrar_chequeos(v.get("mensajes", []))
    if not v.get("ok"):
        _anotar_rechazo(contenido, archivo.name, v.get("mensajes", []))
        st.info(T.DC["rechazado"] + " " + T.DC["revision_detenida"])
        return
    st.subheader(T.DC["paso3"])
    if st.button(T.DC["guardar"], type="primary", key="c2_guardar"):
        st.session_state.pop(_RESULTADO, None)
        _ejecutar(servicio, lambda: servicio.ingestar_y_predecir(contenido, archivo.name), T.DC["progreso"])


def _reemplazo(servicio, ultima):
    with st.expander(T.DC["reemplazar_titulo"]):
        semana = T.semana_corta(ultima).lower()
        st.warning(T.DC["reemplazar_aviso"].format(semana=semana))
        serie = st.session_state.get(_SERIE, 0)
        archivo = st.file_uploader(T.DC["reemplazar_subir"], type=["csv"], key=f"c2_reemplazo_{serie}")
        confirmado = st.checkbox(T.DC["reemplazar_confirmar"].format(semana=semana), key=f"c2_confirmo_{serie}")
        if st.button(T.DC["reemplazar_boton"], disabled=archivo is None or not confirmado, key="c2_reemplazar"):
            contenido, nombre = archivo.getvalue(), archivo.name
            st.session_state.pop(_RESULTADO, None)
            _ejecutar(servicio, lambda: _reemplazar(servicio, contenido, nombre), T.DC["progreso_reemplazo"], "reemplazo")


# ---------------------------------------------------------------- historial
def _filas_historial(servicio):
    filas = []
    h = servicio.historial_ingestas() if hasattr(servicio, "historial_ingestas") else None
    if h is not None:
        for r in h.itertuples():
            modo = "" if pd.isna(r.modo) else str(r.modo)
            if modo.startswith("rechazada"):
                resultado, detalle = T.DC["rechazada"], modo.partition(": ")[2]
            elif modo.startswith("carga_inicial"):
                resultado, detalle = T.DC["inicial"], modo.partition(": ")[2]
            else:
                resultado, detalle = T.DC["aceptada"], modo
            alertas = "" if pd.isna(r.n_alertas) or resultado != T.DC["aceptada"] else int(r.n_alertas)
            semana = "" if pd.isna(r.semana) else str(r.semana)
            filas.append((str(r.momento), semana, resultado, alertas, detalle))
    for r in st.session_state.get(_RECHAZOS, []):
        filas.append((r["momento"], "", T.DC["rechazada"], "",
                      T.DC["solo_revision"].format(motivo=f"{r['nombre']}: {r['motivo']}")))
    return sorted(filas, key=lambda f: f[0], reverse=True)


def _historial(servicio):
    st.subheader(T.DC["historial_titulo"])
    try:
        filas = _filas_historial(servicio)
    except Exception as e:  # noqa: BLE001
        _LOG.exception("historial: %s", e)
        filas = []
    if not filas:
        st.info(T.DC["historial_vacio"])
        return
    columnas = [T.DC[k] for k in ("col_fecha", "col_semana", "col_resultado", "col_alertas", "col_detalle")]
    # tabla con ajuste de línea: el motivo de un rechazo se tiene que leer completo
    celdas = [[esc(c) for c in f] for f in filas]
    tabla(columnas, celdas[:_FILAS_VISIBLES])
    if len(celdas) > _FILAS_VISIBLES:
        with st.expander(T.DC["historial_resto"].format(n=len(celdas) - _FILAS_VISIBLES)):
            tabla(columnas, celdas[_FILAS_VISIBLES:])


def render(servicio):
    estilos()
    E.aplicar()
    st.header(T.DC["titulo"])
    _estado_base(servicio)
    ultima = servicio.ultima_semana()
    E.que_veo("datos_carga")
    _tarjeta_resultado()
    _subir(servicio, ultima)
    st.divider()
    st.subheader(T.DC["simular_titulo"])
    if st.button(T.DC["simular"], help=T.DC["simular_ayuda"], key="c2_simular"):
        st.session_state.pop(_RESULTADO, None)
        _ejecutar(servicio, servicio.simular_siguiente_semana, T.DC["progreso"])
    _reemplazo(servicio, ultima)
    _historial(servicio)
