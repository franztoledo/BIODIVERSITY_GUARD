"""Textos de las páginas «Resumen semanal y mensual», «Buscar municipio» y «Reportar un incidente».

Al importarse registra sus carteles y leyendas en textos.QUE_VEO y textos.LEYENDAS. Las cifras de las reglas se escriben
una sola vez como constantes de este archivo y las usa tanto el texto como el cálculo.
"""
import textos as T

PAGINA_INCIDENTES = "Reportar un incidente"

# Reglas de presentación del resumen (no son KPI ni cambian el semáforo)
SEMANAS_MINIMAS_MES = 3      # un mes con menos semanas guardadas se marca «mes incompleto»
SEMANAS_TENDENCIA = 4        # se comparan las dos más recientes con las dos anteriores
MARGEN_TENDENCIA_PCT = 10    # cambio menor o igual a este porcentaje: «estable»

_REGLA_TENDENCIA = (f"La tendencia mira las últimas {SEMANAS_TENDENCIA} semanas guardadas y compara el promedio de las "
                    f"{SEMANAS_TENDENCIA // 2} más recientes con el de las {SEMANAS_TENDENCIA // 2} anteriores: sube o baja si "
                    f"cambia más de {MARGEN_TENDENCIA_PCT} %; si no, es estable.")
T.QUE_VEO.update({
    "resumen": ("Cada semana guardada: municipios en alerta y urgentes, focos esperados a 7 días, deforestación observada y "
                f"semáforo. {_REGLA_TENDENCIA}",
                "Ver cómo evoluciona la situación sin revisar semana por semana.",
                "Si la tendencia sube, revise la capacidad de atención y avise con tiempo."),
    "resumen_mes": ("Cada mes (según el lunes de cada semana). Alertas, urgentes y en atención: promedio semanal y semana más "
                    "alta (pico). Focos esperados y deforestación: suma de las semanas. Semáforo: el peor de las semanas. "
                    f"Un mes con menos de {SEMANAS_MINIMAS_MES} semanas guardadas es un mes incompleto. {_REGLA_TENDENCIA}",
                    "Comparar meses e informar a quien decide los recursos.",
                    "Al comparar sumas, tenga en cuenta que un mes de cinco semanas suma más que uno de cuatro, y no compare "
                    "un mes incompleto."),
    "buscar_municipio": ("La situación de un municipio en la semana elegida y su historial semana a semana.",
                         "Responder rápido cuando alguien pregunta por un lugar concreto.",
                         "Mire el nivel y la acción sugerida; confirme en terreno antes de movilizar equipos."),
    "incidentes": ("Los avisos de lo que se ve en el terreno, anotados por quienes usan el sistema.",
                   "Dejar constancia y saber qué falta revisar.",
                   "Avise lo que vea y marque como atendido lo que ya se revisó."),
})
T.LEYENDAS.update({
    "resumen": {
        "entradas": [{"color": "rojo", "texto": "Urgente", "forma": "cuadro"},
                     {"color": "ambar", "texto": "Atención", "forma": "cuadro"},
                     {"color": "verde", "texto": "Normal", "forma": "cuadro"},
                     {"color": "gris", "texto": "Sin dato", "forma": "cuadro"}],
        "nota": "Los colores son el semáforo general del periodo. «Cambio» es la diferencia con el periodo anterior: con signo "
                "más hay más que antes; con signo menos, menos."},
    "incidentes": {"entradas": [{"color": "ambar", "texto": "Abierto: falta revisarlo", "forma": "cuadro"},
                                {"color": "verde", "texto": "Atendido: ya se revisó", "forma": "cuadro"}]},
})

# ---------------------------------------------------------------- resumen
RS = {
    "titulo": "Resumen semanal y mensual",
    "ver_por": "Ver por",
    "semana": "Semana",
    "mes": "Mes",
    "periodo": "Periodo",
    "alertas": "Municipios en alerta",
    "urgentes": "Urgentes",
    "atencion": "En atención",
    "alertas_mes": "En alerta (promedio / pico)",
    "urgentes_mes": "Urgentes (promedio / pico)",
    "atencion_mes": "En atención (promedio / pico)",
    "focos": "Focos esperados a 7 días",
    "deter": "Deforestación observada (DETER, ha)",
    "semaforo": "Semáforo general",
    "cambio_alertas": "Cambio en alertas",
    "cambio_focos": "Cambio en focos esperados",
    "sin_anterior": "Sin periodo anterior",
    "no_comparable": "No comparable (mes incompleto)",
    "sin_cambio": "Igual",
    "incompleto": "mes incompleto",
    "semanas_mes": "{n} semana(s)",
    "pico": "pico",
    "promedio": "promedio semanal",
    "grafico_alertas": "Municipios en alerta y urgentes",
    "grafico_focos": "Focos esperados a 7 días",
    "eje_municipios": "Municipios",
    "eje_municipios_mes": "Municipios por semana",
    "eje_focos": "Focos",
    "tabla": "Cuadro por periodo",
    "descargar": "Descargar resumen en CSV",
    "archivo": "resumen_{modo}.csv",
    "incidentes_titulo": "Incidentes del periodo",
    "incidentes_nota": "Los avisos se cuentan en el periodo de la semana que se estaba viendo al reportarlos. «Atendidos» son "
                       "los de ese periodo que ya se revisaron.",
    "incidentes_vacio": "No hay incidentes reportados en estos periodos.",
    "reportados": "Reportados",
    "atendidos": "Atendidos",
    "tendencia": {"sube": "suben", "baja": "bajan", "estable": "se mantienen estables"},
    "tendencia_frase": "En las últimas {n} semanas guardadas, los municipios en alerta {alertas} (promedio de {a_ahora} "
                       "frente a {a_antes}) y los focos esperados {focos} (promedio de {f_ahora} frente a {f_antes}).",
    "tendencia_sin_datos": "Todavía no hay {n} semanas guardadas para calcular la tendencia.",
    "sin_datos": "No hay semanas guardadas para resumir.",
    "error": "No se pudo preparar el resumen.",
}

# ---------------------------------------------------------------- buscar municipio
BM = {
    "titulo": "Buscar municipio",
    "buscar": "Municipio (escriba para buscar)",
    "elegir": "Elija o escriba el nombre de un municipio",
    "indicacion": "Hay {n} municipios. Elija uno para ver su situación.",
    "situacion": "Situación esta semana",
    "nivel": "Nivel",
    "en_alerta": "¿Está en alerta?",
    "si": "Sí",
    "no": "No",
    "riesgo": "Riesgo de fuego (Frente 2)",
    "focos7": "Focos esperados a 7 días",
    "focos30": "Focos esperados a 30 días",
    "accion": "Acción sugerida para el municipio",
    "plan": "Plan de su estado ({estado})",
    "avisar": "A quién avisar",
    "historial": "Historial semana a semana",
    "grafico": "Focos esperados a 7 días y nivel de cada semana",
    "eje": "Focos esperados",
    "resto": "Sin alerta",
    "col_semana": "Semana",
    "col_alerta": "En alerta",
    "col_riesgo": "Riesgo de fuego",
    "descargar": "Descargar historial en CSV",
    "archivo": "historial_{municipio}_{uf}.csv",
    "sin_historial": "No hay historial guardado para este municipio.",
    "incidentes": "Incidentes reportados en este municipio",
    "sin_dato": "Sin dato",
    "sin_municipios": "No hay municipios para esta semana.",
    "error": "No se pudo preparar la ficha del municipio.",
}

# ---------------------------------------------------------------- incidentes
IC = {
    "titulo": "Reportar un incidente",
    "aviso": "Es una demostración: el aviso queda guardado en el sistema, pero no envía correos ni mensajes a nadie.",
    "formulario": "Avisar de algo que se ve en el terreno",
    "municipio": "Municipio (escriba para buscar; los que están en alerta aparecen primero)",
    "en_alerta": "en alerta",
    "tipo": "Qué se vio",
    "nota": "Nota (opcional). No escriba nombres, teléfonos ni otros datos personales.",
    "boton": "Avisar",
    "enviado": "Aviso guardado. Ya aparece en la lista de incidentes abiertos.",
    "abiertos": "Incidentes abiertos",
    "sin_abiertos": "No hay incidentes abiertos.",
    "recortada": "Se muestran los {n} más recientes de {total} incidentes abiertos.",
    "atender": "Marcar como atendido",
    "atendidos": "Atendidos (los últimos {n})",
    "sin_atendidos": "Todavía no hay incidentes atendidos.",
    "columnas": ["Estado", "Reportado", "Municipio", "Qué se vio", "Nota", "Semana vista"],
    "col_atendido": "Atendido",
    "abierto": "Abierto",
    "atendido": "Atendido",
    "sin_nota": "Sin nota",
    "no_disponible": "El servicio en uso no permite guardar avisos.",
    "inicio_uno": "{n} incidente abierto. Ver la lista",
    "inicio_varios": "{n} incidentes abiertos. Ver la lista",
    "error": "No se pudo abrir la lista de incidentes.",
}
ATENDIDOS_VISIBLES = 20
ABIERTOS_VISIBLES = 100
