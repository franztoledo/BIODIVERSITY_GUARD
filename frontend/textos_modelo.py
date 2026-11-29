"""Textos de las secciones «Por qué elegimos estos modelos» y «Matrices de confusión».

Al importarse registra sus carteles y leyendas en textos.QUE_VEO y textos.LEYENDAS. Las cifras no van aquí: las pone el
código a partir de resultados/ y de modelos_metadata.json.
"""
import estilos as E
import textos as T

COLOR_ELEGIDO, COLOR_OTROS, COLOR_MATRIZ = "#1F5A8C", "#9AA8BA", "#2171B5"
E.COLORES_LEYENDA.update({"modelo_elegido": COLOR_ELEGIDO, "modelo_otro": COLOR_OTROS, "matriz_azul": COLOR_MATRIZ,
                          "matriz_claro": "#C6DBEF"})

T.QUE_VEO.update({
    "comparacion_modelos": ("Cómo le fue a cada modelo candidato con los mismos datos.",
                            "Justificar por qué usamos estos modelos.",
                            "Comparar el elegido con los demás y con la referencia simple."),
    "matriz_confusion": ("Cuántas veces el modelo acertó y con qué se confundió, en datos de 2025 que no usó para aprender.",
                         "Ver qué tipo de errores comete, no solo cuántos.",
                         "Mire la diagonal y, sobre todo, los casos graves que el modelo no reconoció."),
})
T.LEYENDAS.update({
    "comparacion_modelos": {
        "entradas": [{"color": "modelo_elegido", "texto": "Barra resaltada: modelo elegido", "forma": "cuadro"},
                     {"color": "modelo_otro", "texto": "Otros candidatos", "forma": "cuadro"}],
        "nota": "La línea fina de cada barra es la variación entre las pruebas de validación."},
    "matriz_confusion": {
        "entradas": [{"color": "matriz_azul", "texto": "Azul intenso: gran parte de los casos reales de la fila", "forma": "cuadro"},
                     {"color": "matriz_claro", "texto": "Azul claro: pocos casos", "forma": "cuadro"}],
        "nota": "Cada fila es lo que realmente ocurrió; cada columna, lo que el modelo predijo; la diagonal son los aciertos."},
})

# ---------------------------------------------------------------- comparación de modelos
MC = {
    "titulo": "Por qué elegimos estos modelos",
    "pestanas": {"f1_7d": "Focos a 7 días", "f1_30d": "Focos a 30 días", "f2": "Riesgo de fuego"},
    "medida": {"f1_7d": "un error medio", "f1_30d": "un error medio", "f2": "una nota F1 macro"},
    "eje": {"f1_7d": "Error medio en validación, focos por municipio (menos es mejor)",
            "f1_30d": "Error medio en validación, focos por municipio (menos es mejor)",
            "f2": "F1 macro en validación, de 0 a 1 (más es mejor)"},
    "unidad": {"f1_7d": "focos por municipio", "f1_30d": "focos por municipio", "f2": "puntos de F1 macro"},
    "sisam": {"con": "con SISAM", "sin": "sin SISAM", "no aplica": ""},
    "tratamiento": {"pesos": "con pesos de clase", "sin_remuestreo": "sin remuestreo", "smote": "con SMOTE"},
    "defecto": "parámetros por defecto",
    "sin_configuracion": "no aplica",
    "elegido": "Elegido",
    "si": "Sí",
    "no": "No",
    "columnas": ["Modelo", "Configuración", "Resultado en validación", "Resultado en 2025", "Elegido"],
    "tabla_nota": "Una fila por modelo con su mejor resultado de validación. Si la configuración elegida no es esa, aparece "
                  "en una fila aparte.",
    "validacion": "En validación, {nombre} ({config}) tiene {medida} de {valor} y queda en el puesto {puesto} de {n} "
                  "configuraciones probadas: {veredicto}.",
    "veredicto": {"primero": "es el mejor",
                  "empatado": "queda prácticamente empatado con el mejor",
                  "peor": "queda a {diferencia} {unidad} de diferencia del mejor"},
    "primero": "El primero es {rival}, con {valor_rival}: la diferencia es de {diferencia} {unidad} y la variación entre "
               "pruebas del elegido es de {desv}.",
    "segundo": "El segundo es {rival}, con {valor_rival}: la diferencia es de {diferencia} {unidad} y la variación entre "
               "pruebas del elegido es de {desv}.",
    "prueba_primero": "En 2025 tiene {medida} de {valor} y queda en el puesto {puesto} de {n}: es el mejor.",
    "prueba_otro": "En 2025 tiene {medida} de {valor} y queda en el puesto {puesto} de {n}, a {diferencia} {unidad} de "
                   "diferencia del mejor, que fue {rival} con {valor_rival}. Ese resultado de 2025 no se usó para elegir.",
    "nombre_referencia": {"persistencia": "repetir lo observado (persistencia)", "lineal": "la regresión lineal"},
    "error": {"sube": "el error es {pct} % menor", "baja": "el error es {pct} % mayor"},
    "nota": {"sube": "la nota es {pct} % más alta", "baja": "la nota es {pct} % más baja"},
    "referencia": "Frente a {referencia}, en validación {cambio} (de {antes} a {ahora}).",
    "referencia_2025": "En 2025 {cambio} (de {antes} a {ahora}).",
    "referencia_en_variacion": "La ventaja en validación es menor que la variación entre pruebas ({desv}).",
    "sin_lineal": "En este frente no se probó una regresión lineal.",
    "nota_empate": "Una diferencia menor que la variación entre pruebas no es una diferencia real.",
    # Regla de elección del notebook de modelado avanzado (secciones 5 y 6). Sin cifras a propósito.
    "criterio": "Cómo se eligió: para cada pronóstico, el modelo con el menor error promedio en la validación (en riesgo de "
                "fuego, la nota F1 macro más alta), ajustado y evaluado sin mirar 2025. Los datos de humo SISAM solo se usan "
                "si mejoran lo suficiente y en la mayoría de las pruebas.",
    "criterio_sisam": {"sin": "En este pronóstico no alcanzaron esa mejora: se usa sin SISAM.",
                       "con": "En este pronóstico sí alcanzaron esa mejora: se usa con SISAM."},
    "sin_datos": "No se pudo leer el archivo de resultados de los modelos, así que la comparación no se muestra.",
    "f1_referencia_abajo": "La comparación con referencias simples está en «Por qué elegimos estos modelos», más abajo.",
}

# ---------------------------------------------------------------- matrices de confusión
MX = {
    "titulo": "Matrices de confusión",
    "intro": "Resultados del modelo elegido con datos de 2025, que no usó para aprender.",
    "pestanas": ["Riesgo de fuego", "Alerta"],
    "filas": "Se usan {usadas} de las {total} filas de 2025: las que tienen la clase de riesgo de la semana actual, igual "
             "que las cifras publicadas arriba.",
    "real": "Real: {clase}",
    "predicho": "Predijo: {clase}",
    "eje_real": "Lo que realmente ocurrió",
    "eje_predicho": "Lo que predijo el modelo",
    "plural": {"Bajo": "Bajos", "Moderado": "Moderados", "Alto": "Altos", "Crítico": "Críticos"},
    "por_clase": "**{clase}**: de cada 10 casos reales {plural}, el modelo reconoció {recall}; cuando dijo {clase}, acertó "
                 "{precision} de cada 10.",
    "confusiones_titulo": "Las dos confusiones más frecuentes: ",
    "confusion": "{real} se tomó por {predicho} en {casos} casos ({pct} % de los casos reales {plural})",
    "una_clase": "El {pct} % de los errores se queda a una sola clase de distancia.",
    "alerta_definicion": "Hubo alerta real cuando los focos observados la semana siguiente superaron el umbral de la "
                         "temporada ({seca} focos en la seca, {humeda} en la húmeda). El modelo avisó cuando {k} por los "
                         "focos pronosticados superó ese mismo umbral. Cada caso es un municipio en una semana.",
    "alerta_real": ["No hubo alerta real", "Hubo alerta real"],
    "alerta_predicha": ["El modelo no avisó", "El modelo avisó"],
    "alerta_recall": "De cada 10 casos con alerta real, el modelo avisó en {n}. Detectó el {pct} %.",
    "alerta_precision": "Cuando el modelo avisó, acertó {n} de cada 10 veces.",
    "alerta_falsas": "Avisó de más en el {pct} % de los casos sin alerta real: en promedio {semana} por semana en {semanas} "
                     "semanas.",
    "no_publicada": "Esta matriz no se muestra porque no reproduce las métricas publicadas del modelo.",
    "sin_archivo": "No está el archivo de matrices (resultados/matrices_confusion_2025.json), así que no se muestran.",
}
