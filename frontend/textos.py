"""Textos de las páginas Qué hacer, Confianza del modelo, Datos y carga, Detalle técnico y Ayuda.

Todo lo que ve el usuario se cambia aquí. No hay lógica de KPI ni umbrales: solo frases y formato de fechas.
"""
from datetime import date, timedelta

# ---------------------------------------------------------------- navegación (nombres de páginas de app.py)
PAGINA_INICIO = "Inicio"
PAGINA_TRAS_VER_ALERTAS = PAGINA_INICIO
PAGINA_TRAS_QUE_HACER = PAGINA_INICIO

# ---------------------------------------------------------------- estados (contrato 4.2: siempre texto e ícono)
ESTADO_PALABRA = {"verde": "Normal", "ambar": "Atención", "rojo": "Urgente", "sin_dato": "Sin dato"}
ESTADO_ICONO = {"verde": "🟢", "ambar": "🟠", "rojo": "🔴", "sin_dato": "⚪"}
SIN_DATO = "Sin dato"

# ---------------------------------------------------------------- fechas
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def dia_mes(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]}"


def semana_larga(semana: str) -> str:
    """'2026-10-19' -> 'Semana del 19 al 25 de octubre de 2026'."""
    a = date.fromisoformat(str(semana)[:10])
    b = a + timedelta(days=6)
    if a.month == b.month:
        return f"Semana del {a.day} al {dia_mes(b)} de {b.year}"
    return f"Semana del {dia_mes(a)} al {dia_mes(b)} de {b.year}"


def semana_corta(semana: str) -> str:
    return "Semana del " + dia_mes(date.fromisoformat(str(semana)[:10]))


def semana_siguiente(semana: str) -> str:
    return (date.fromisoformat(str(semana)[:10]) + timedelta(days=7)).isoformat()


def plural(n: int, uno: str, varios: str) -> str:
    return f"{n:,} {uno if n == 1 else varios}"


# ---------------------------------------------------------------- Qué hacer
QH = {
    "titulo": "Qué hacer",
    "hoy": "Acción de hoy",
    "sin_alertas": "Ningún municipio está en alerta. Seguir la rutina semanal.",
    "conteo": "{urgentes} y {atencion} en atención.",
    "urgente_uno": "municipio urgente",
    "urgente_varios": "municipios urgentes",
    "empezar": "Empiece por: {lista}.",
    "tabla_titulo": "Acciones según el nivel del municipio",
    "col_nivel": "Nivel",
    "col_cuando": "Cuándo aplica",
    "col_hoy": "Hoy",
    "col_semana": "Esta semana",
    "col_quien": "Quién la hace",
    "col_limite": "Límite del dato",
    "capacidad_sobre": "Hay más alertas que la capacidad de atención",
    "plan_titulo": "Plan por estado",
    "plan_nota": "Cantidad de municipios por nivel. La acción y el aviso corresponden al nivel más alto del estado.",
    "col_estado": "Estado",
    "col_urgente": "🔴 Urgente",
    "col_atencion": "🟠 Atención",
    "col_normal": "🟢 Normal",
    "col_sin_focos": "Sin focos",
    "col_accion": "Acción principal",
    "col_avisar": "A quién avisar",
    "plan_vacio": "No hay plan por estado para esta semana.",
    "senales_titulo": "Otras señales de la semana",
    "senales_nota": "Son datos observados. No cambian la lista de alertas.",
    "deforestacion": "Deforestación reciente (satélite DETER)",
    "aire": "Calidad del aire (PM2.5)",
    "senal_sin_dato": "No hay dato de esta señal para la semana.",
    "senal_normal": "Sin acción especial.",
    "senal_hacer": "Qué hacer",
    "senal_semana": "Esta semana",
    "senal_quien": "Quién",
    "error": "No se pudo preparar el plan de la semana. Revise que la semana tenga datos cargados.",
}

# ---------------------------------------------------------------- Confianza del modelo
CM = {
    "titulo": "Confianza del modelo",
    "intro": "Estos tres indicadores dicen cuánto se puede confiar en el pronóstico.",
    "estados": {"verde": "Modelo al día", "ambar": "Vigilar", "rojo": "Actualizar el modelo", "sin_dato": "Sin dato"},
    "evaluado": "Evaluado con datos reales hasta la {semana}.",
    "frase_mae": "En promedio, el modelo se equivoca en {valor} focos por municipio. Máximo aceptado: {umbral}.",
    "frase_recall": "De cada 10 municipios con fuego, el modelo avisó a {valor}. Mínimo aceptado: {umbral}.",
    "frase_fa": "De cada 100 municipios sin fuego fuerte, el modelo avisó de más en {valor}. Máximo aceptado: {umbral}.",
    "frase_sin_dato": "Todavía faltan semanas con dato real para calcularlo.",
    "umbral_max": "La marca negra es el máximo aceptado: {umbral}. A la izquierda está bien.",
    "umbral_min": "La marca negra es el mínimo aceptado: {umbral}. A la derecha está bien.",
    "estado_indicador": {"verde": "Dentro de lo aceptado", "rojo": "Fuera de lo aceptado", "ambar": "Vigilar",
                         "sin_dato": "Sin dato"},
    "icono_indicador": {"verde": "🟢", "rojo": "🔴", "ambar": "🟠", "sin_dato": "⚪"},
    "que_mide": "Qué mide: {ayuda}\n\nNombre técnico: {tecnico}.",
    "accion": "Qué hacer: {accion}",
    "historial_titulo": "Las últimas 8 semanas",
    "historial_nota": "Cada casilla es el estado del modelo en una semana con dato real.",
    "historial_vacio": "Aún no hay semanas evaluadas.",
    "error": "No se pudo calcular la confianza del modelo para esta semana.",
}

# ---------------------------------------------------------------- Datos y carga
DC = {
    "titulo": "Datos y carga",
    "base": "Base de datos: {motor} · {observaciones} registros semanales · {predicciones} pronósticos · "
            "última carga: {carga} · modelo {version}",
    "sin_carga": "sin cargas",
    "base_detalle": "Registros por tabla",
    "base_error": "No se pudo leer el estado de la base de datos.",
    "esperada": "Semana esperada: {semana} (lunes {iso}).",
    "paso1": "1. Subir el archivo de la semana",
    "instrucciones": "Un archivo CSV con una sola semana y todos los municipios. Primero se revisa; nada se guarda todavía.",
    "descargar": "Descargar semana de ejemplo",
    "descargar_ayuda": "Es la próxima semana. Súbala tal cual, o borre una columna para ver un rechazo.",
    "sin_ejemplo": "No quedan más semanas de ejemplo para descargar.",
    "subir": "Archivo CSV de la semana",
    "paso2": "2. Revisión del archivo",
    "chequeos": {"columnas": "Columnas completas", "semana": "Semana correcta", "numeros": "Datos válidos",
                 "municipios": "Municipios correctos", "otro": "Revisión del archivo"},
    "rechazado": "El archivo no pasó la revisión. No se guardó nada. Corríjalo y vuelva a subirlo.",
    "revision_detenida": "La revisión se detiene en el primer problema: puede haber otros.",
    "paso3": "3. Guardar",
    "guardar": "Guardar y calcular alertas",
    "progreso": "Guardando la semana y calculando las alertas...",
    "progreso_reemplazo": "Reemplazando la semana y calculando las alertas...",
    "progreso_listo": "Proceso terminado",
    "progreso_fallo": "No se completó",
    "simular_titulo": "Demostración",
    "simular": "Simular siguiente semana",
    "simular_ayuda": "Carga la siguiente semana simulada, como si llegara del módulo de IA. Guarda en la base.",
    "cargada": "{semana} cargada. {alertas} en alerta, {urgentes}.",
    "reemplazada": "{semana} reemplazada. {alertas} en alerta, {urgentes}.",
    "municipio_uno": "municipio",
    "municipio_varios": "municipios",
    "urgente_uno": "urgente",
    "urgente_varios": "urgentes",
    "ver_alertas": "Ver alertas",
    "que_hacer": "Qué hacer",
    "cambio_modelo": "Cambió el control del modelo. {texto} Revise la página Confianza del modelo.",
    "fallo": "No se pudo completar: {mensaje}",
    "reemplazar_titulo": "Reemplazar la última semana",
    "reemplazar_aviso": "Úselo solo para corregir un archivo equivocado. Se borran los datos y las alertas de la {semana} "
                        "y se calculan de nuevo con el archivo que suba. No se puede deshacer.",
    "reemplazar_subir": "Archivo CSV corregido de la misma semana",
    "reemplazar_confirmar": "Entiendo que se reemplazan los datos y las alertas de la {semana}.",
    "reemplazar_boton": "Reemplazar semana",
    "reemplazar_no_disponible": "El servicio en uso todavía no permite reemplazar semanas.",
    "reemplazar_ejemplo": "Servicio de ejemplo: el reemplazo es solo una demostración, no se guardó nada.",
    "historial_titulo": "Historial de cargas",
    "historial_vacio": "Aún no hay cargas registradas.",
    "historial_resto": "Ver {n} cargas anteriores",
    "col_fecha": "Fecha",
    "col_semana": "Semana",
    "col_resultado": "Resultado",
    "col_alertas": "Alertas",
    "col_detalle": "Detalle o motivo",
    "aceptada": "✔ Aceptada",
    "rechazada": "✖ Rechazada",
    "inicial": "Carga inicial",
    "solo_revision": "Solo revisión, en esta sesión: {motivo}",
}

# ---------------------------------------------------------------- Detalle técnico
DT = {
    "titulo": "Detalle técnico",
    "intro": "Los indicadores con sus nombres técnicos, sus fichas y sus gráficos.",
    "seccion": "Sección",
    "secciones": ["Indicadores", "Proyección", "Riesgo de fuego", "Contexto", "Control del modelo"],
    "estado_modelo": "Estado del modelo",
    "colores": {"verde": "Verde", "ambar": "Ámbar", "rojo": "Rojo", "sin_dato": "Sin dato"},
    "sin_datos": "No hay datos para mostrar con esta selección.",
    "sin_kpi": "El servicio no devolvió KPI para esta semana.",
    "ficha_titulo": "¿De dónde sale este umbral?",
    "sin_ficha": "Este KPI aún no tiene ficha de sustento.",
    "sin_alertas_tabla": "No hay alertas disponibles para esta semana.",
    "sin_alertas": "Ningún municipio en alerta esta semana.",
    "filtro_estado": "Filtrar por estado",
    "estado": "Estado",
    "todos": "Todos",
    "dentro_capacidad": "dentro de la capacidad",
    "sobre_capacidad": "supera la capacidad base: atender por prioridad",
    "proy_7": "Focos proyectados a 7 días",
    "proy_30": "Focos proyectados a 30 días",
    "por_estado": "Por estado",
    "por_municipio": "Por municipio (los 15 con más focos a 7 días)",
    "real_vs_pred": "Real contra predicho (focos por semana, 7 días)",
    "sin_linea": "Las semanas sin línea azul son proyecciones sin dato real todavía.",
    "mapa": "Mapa por nivel de focos",
    "sin_coordenadas": "Sin coordenadas para dibujar el mapa.",
    "riesgo_distribucion": "Distribución de clases por estado (municipios)",
    "riesgo_top": "Municipios con mayor probabilidad de clase Crítico",
    "riesgo_sin_prob": "Sin probabilidades para esta selección.",
    "riesgo_sin_clase": "{n} municipios sin clase de riesgo disponible esta semana (se muestran como «Sin dato»).",
    "riesgo_tabla": "Clase y probabilidades por municipio",
    "ctx_vacio": "No hay datos de contexto para esta semana.",
    "ctx_sin_umbrales": "El servicio no entrega umbrales de contexto; se muestran solo los valores.",
    "ctx_nota": "Contexto: no entra al cálculo de alertas. Rojo solo para el nivel crítico; los demás niveles en tonos neutros.",
    "ctx_tabs": ["Riesgo de fuego INPE", "PM2.5", "Deforestación DETER"],
    "sin_inpe": "Sin dato de riesgo de fuego INPE para esta semana.",
    "sin_pm": "Sin dato de PM2.5 para esta semana.",
    "sin_deter": "Sin dato DETER para esta semana.",
    "ctrl_vacio": "Aún no hay semanas con dato real para calcular los KPI de control.",
    "ctrl_reentrenar": "🔴 Reentrenar recomendado.",
    "ctrl_fuera": "Semanas fuera de umbral entre las últimas 4: {n}.",
    "ctrl_series": ["Error medio móvil de 4 semanas (focos)", "Recall de alerta (%)", "Tasa de falsas alarmas (%)"],
    "ctrl_tabla": "Ver tabla de control",
}

# ---------------------------------------------------------------- Ayuda
AY = {
    "titulo": "Ayuda",
    "glosario_titulo": "Glosario",
    "col_pantalla": "En pantalla",
    "col_significa": "Qué significa",
    "col_tecnico": "Nombre técnico",
    "glosario": [
        ("Focos de calor esperados en 7 días / en 30 días", "Cuántos puntos de calor se pronostican por municipio.", "focos_7d / focos_30d"),
        ("Sin focos / Normal / Atención / Urgente", "Qué tan fuerte es la cantidad de focos para la temporada.", "nivel_focos: Sin focos / Habitual / Elevado / Muy elevado"),
        ("Riesgo de fuego: bajo / moderado / alto / crítico", "Qué tan fácil es que el fuego prenda y avance.", "clase_riesgo"),
        ("Posibilidad de riesgo crítico", "Cuánto cree el modelo que el riesgo será crítico.", "prob_critico"),
        ("Municipio en alerta", "El modelo pide revisar este municipio.", "es_alerta"),
        ("Orden de atención", "Por cuál municipio empezar.", "prioridad"),
        ("Indicador", "Una medida que se vigila cada semana.", "KPI"),
        ("Error del modelo (focos de diferencia en promedio)", "Cuánto se aleja el pronóstico de lo que pasó.", "MAE móvil de 4 semanas"),
        ("Alertas acertadas", "De cada 10 municipios con fuego, cuántos avisó el modelo.", "Recall de alerta"),
        ("Avisos que no se confirmaron", "Municipios avisados en los que luego no hubo fuego fuerte.", "Falsas alarmas"),
        ("Actualizar el modelo", "Volver a entrenarlo con datos recientes.", "Reentrenar"),
        ("Pronóstico de focos", "La parte del sistema que estima cuántos focos habrá.", "Frente 1"),
        ("Riesgo de fuego", "La parte del sistema que clasifica el riesgo.", "Frente 2"),
        ("Deforestación reciente (satélite DETER)", "Área que el satélite ya vio deforestada.", "DETER"),
    ],
    "colores_titulo": "Cómo leer los colores",
    "colores_nota": "Cada color va siempre con su palabra y su ícono. El rojo se usa solo para lo urgente o crítico.",
    "col_color": "Color",
    "col_hacer": "Qué hacer",
    "colores": [
        ("verde", "Dentro de lo esperado.", "Seguir la rutina semanal."),
        ("ambar", "Cerca del límite o por encima de lo habitual.", "Vigilar a diario."),
        ("rojo", "Muy por encima de lo habitual o fuera de lo aceptado.", "Actuar ahora."),
        ("sin_dato", "No hay dato real para calcular.", "Esperar el dato observado."),
    ],
    "modelo_titulo": "Estado del modelo",
    "modelo": "- **Modelo al día**: los tres indicadores están dentro de lo aceptado.\n"
              "- **Vigilar**: algún indicador salió de lo aceptado.\n"
              "- **Actualizar el modelo**: el error o las alertas acertadas llevan dos semanas seguidas fuera.",
    "limites_titulo": "Límites de este sistema",
    "limites": [
        "Los datos de 2026 son **simulados** a partir de fuentes públicas (INPE, NASA POWER, SISAM).",
        "El dato SISAM de 2026 es un **pronóstico**, no una medición.",
        "La **capacidad de atención de 70 municipios** es un supuesto del equipo. No hay dato oficial.",
        "El **riesgo de fuego del INPE** se calcula a partir del clima.",
        "La **deforestación (DETER) se observa**, no se predice, y llega con retraso.",
        "El aviso es semanal: no dice el día ni el lugar exacto del fuego.",
    ],
    "etica_titulo": "Ética y uso responsable",
    "etica": [
        "Las alertas apoyan una decisión. **No la reemplazan**: confirme en terreno antes de movilizar equipos.",
        "Un municipio sin alerta **no está libre de riesgo**. Mantenga la rutina y escuche los reportes locales.",
        "No use las alertas para **sancionar o señalar** a personas o comunidades. No identifican responsables.",
        "Reparta los recursos considerando también a las comunidades vulnerables y territorios indígenas, "
        "aunque tengan menos focos.",
        "Informe los errores: un aviso no confirmado o un fuego sin aviso ayudan a mejorar el modelo.",
        "Las recomendaciones son del equipo del proyecto. **No son una norma oficial.**",
    ],
}
