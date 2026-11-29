"""Comparación de los modelos candidatos y matrices de confusión de 2025.

No entrena ni predice: lee lo que ya guardaron los notebooks en `resultados/` y `ia_models/modelos_metadata.json`.
Las frases se arman con las plantillas que recibe (frontend/textos_modelo.py), así los textos quedan en el frontend.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
RUTA_AVANZADO = RAIZ / "resultados" / "avanzado_metricas.csv"
RUTA_BASE = RAIZ / "resultados" / "baseline_metricas.csv"
RUTA_PREDICCIONES = RAIZ / "resultados" / "avanzado_predicciones_2025.csv"
RUTA_PANEL = RAIZ / "datos" / "datasets_preparation" / "dataset_panel_PREPARADO.csv"
RUTA_MATRICES = RAIZ / "resultados" / "matrices_confusion_2025.json"
RUTA_META = RAIZ / "ia_models" / "modelos_metadata.json"

FRENTES = ("f1_7d", "f1_30d", "f2")
# frente -> (métrica, subconjunto de filas, ¿menor es mejor?, decimales)
METRICA = {"f1_7d": ("MAE", "todas", True, 3), "f1_30d": ("MAE", "todas", True, 3), "f2": ("F1_macro", "con_clase_t", False, 4)}
NOMBRES = {"persistencia": "Repetir lo observado (persistencia)", "lineal": "Regresión lineal", "arbol": "Árbol de decisión",
           "arbol_balanceado": "Árbol balanceado", "rf": "Random Forest", "xgb": "XGBoost", "lgbm": "LightGBM"}
CLAVE_ALGORITMO = {"LightGBM": "lgbm", "XGBoost": "xgb", "Random Forest": "rf"}
REPETIDA = "ajustado_con_parametros_de_7d"  # a 30 días repite el resultado de validación de «ajustado» y no tiene 2025
LLAVE = ["modelo", "variante", "tratamiento", "sisam"]
TOLERANCIA = 0.005


def leer_meta() -> dict:
    return json.loads(RUTA_META.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- comparación de modelos
def cargar_metricas() -> pd.DataFrame:
    """Une las métricas de la línea base y de los modelos avanzados en una sola tabla larga."""
    base = pd.read_csv(RUTA_BASE, encoding="utf-8").assign(variante="baseline", tratamiento="no aplica")
    avanzado = pd.read_csv(RUTA_AVANZADO, encoding="utf-8")
    d = pd.concat([avanzado, base], ignore_index=True)
    return d[d.evaluacion.isin(["cv_promedio", "cv_desviacion", "prueba_2025"])]


def configuraciones(metricas: pd.DataFrame, frente: str) -> pd.DataFrame:
    """Una fila por configuración probada en validación: modelo, variante, tratamiento, sisam, cv, desv, p2025."""
    metrica, subconjunto = METRICA[frente][:2]
    d = metricas[(metricas.frente == frente) & (metricas.metrica == metrica) & (metricas.subconjunto == subconjunto)]
    t = d.groupby(LLAVE + ["evaluacion"])["valor"].first().unstack("evaluacion")
    t = t.reindex(columns=["cv_promedio", "cv_desviacion", "prueba_2025"]).reset_index()
    t.columns.name = None
    t = t.rename(columns={"cv_promedio": "cv", "cv_desviacion": "desv", "prueba_2025": "p2025"}).dropna(subset=["cv"])
    ajustadas = set(map(tuple, t.loc[t.variante == "ajustado", ["modelo", "tratamiento", "sisam"]].values))
    repetida = (t.variante == REPETIDA) & t[["modelo", "tratamiento", "sisam"]].apply(tuple, axis=1).isin(ajustadas)
    return t[~repetida].reset_index(drop=True)


def clave_elegida(meta: dict, frente: str) -> dict:
    m = meta["modelos"][frente]
    return {"modelo": CLAVE_ALGORITMO[m["algoritmo"]], "variante": "ajustado",
            "tratamiento": m["tratamiento_desbalance"] or "no aplica",
            "sisam": "con" if m["lista_variables"] == "con_sisam" else "sin"}


def posicion(valores, valor, menor_mejor: bool) -> int:
    """Puesto de `valor` entre `valores` (1 = primero)."""
    v = np.asarray([x for x in valores if x == x], dtype=float)
    return 1 + int((v < valor).sum() if menor_mejor else (v > valor).sum())


def veredicto(puesto: int, diferencia: float, desviacion: float) -> str:
    """Regla de empate: 'primero', 'empatado' (diferencia menor que la variación entre pruebas) o 'peor'."""
    if puesto == 1:
        return "primero"
    return "empatado" if diferencia < desviacion else "peor"


def mejora_pct(elegido: float, referencia: float, menor_mejor: bool) -> float:
    """Porcentaje de reducción del error (menor es mejor) o de aumento de la nota. Negativo = peor que la referencia."""
    cambio = referencia - elegido if menor_mejor else elegido - referencia
    return 100.0 * cambio / referencia


def _ordenar(t: pd.DataFrame, columna: str, menor_mejor: bool) -> pd.DataFrame:
    return t.sort_values(columna, ascending=menor_mejor, kind="mergesort")


def _fila(t: pd.DataFrame) -> dict | None:
    return None if t.empty else t.iloc[0].to_dict()


def comparar(metricas: pd.DataFrame, meta: dict, frente: str) -> dict:
    """Todo lo que la página muestra de un frente: tabla de candidatos, elegido, primeros puestos y referencias."""
    menor = METRICA[frente][2]
    todas = configuraciones(metricas, frente)
    clave = clave_elegida(meta, frente)
    es = np.logical_and.reduce([todas[c] == v for c, v in clave.items()])
    if int(es.sum()) != 1:
        raise ValueError(f"No se encontró una única fila del modelo elegido de {frente}: {clave}")
    todas = todas.assign(elegido=es)
    elegido = _fila(todas[todas.elegido])
    # el mejor resultado de validación de cada modelo, más la configuración elegida si no es esa
    barras = _ordenar(todas, "cv", menor).drop_duplicates("modelo")
    if not barras.elegido.any():
        barras = pd.concat([barras, todas[todas.elegido]])
    barras = _ordenar(barras, "cv", menor).reset_index(drop=True)

    orden = _ordenar(todas, "cv", menor)
    puesto = posicion(todas.cv, elegido["cv"], menor)
    primero = _fila(orden)
    rival = _fila(orden[~orden.elegido]) if puesto == 1 else primero
    diferencia = abs(elegido["cv"] - rival["cv"])

    con_2025 = todas.dropna(subset=["p2025"])
    puesto_2025 = posicion(con_2025.p2025, elegido["p2025"], menor)
    primero_2025 = _fila(_ordenar(con_2025, "p2025", menor))

    referencias = {}
    for nombre in ("persistencia", "lineal"):
        r = _fila(_ordenar(todas[todas.modelo == nombre], "cv", menor))
        if r is None:
            continue
        referencias[nombre] = {
            **r,
            "mejora_cv": mejora_pct(elegido["cv"], r["cv"], menor),
            "mejora_2025": None if r["p2025"] != r["p2025"] else mejora_pct(elegido["p2025"], r["p2025"], menor),
            "menor_que_variacion": abs(elegido["cv"] - r["cv"]) < elegido["desv"],
        }
    return {"frente": frente, "menor_mejor": menor, "todas": todas, "barras": barras, "elegido": elegido,
            "puesto": puesto, "n": len(todas), "rival": rival, "diferencia": diferencia,
            "veredicto": veredicto(puesto, diferencia, elegido["desv"]),
            "puesto_2025": puesto_2025, "n_2025": len(con_2025), "primero_2025": primero_2025,
            "diferencia_2025": abs(elegido["p2025"] - primero_2025["p2025"]), "referencias": referencias}


def configuracion_texto(fila: dict, x: dict) -> str:
    """'sin SISAM, con SMOTE' (palabras de textos_modelo)."""
    partes = [x["sisam"][fila["sisam"]]]
    if fila["tratamiento"] != "no aplica":
        partes.append(x["tratamiento"][fila["tratamiento"]])
    if fila["variante"] == "defecto":
        partes.append(x["defecto"])
    return ", ".join(p for p in partes if p) or x["sin_configuracion"]


def numero(valor, frente: str) -> str:
    return "Sin dato" if valor is None or valor != valor else f"{valor:.{METRICA[frente][3]}f}"


def frases(c: dict, x: dict) -> dict:
    """Frases generadas por regla: {'validacion', 'prueba', 'referencias': [...], 'nota': str | None}."""
    f, e, rival = c["frente"], c["elegido"], c["rival"]
    unidad = x["unidad"][f]
    datos = dict(nombre=NOMBRES[e["modelo"]], config=configuracion_texto(e, x), medida=x["medida"][f],
                 valor=numero(e["cv"], f), puesto=c["puesto"], n=c["n"], unidad=unidad,
                 desv=numero(e["desv"], f), diferencia=numero(c["diferencia"], f),
                 rival=f"{NOMBRES[rival['modelo']]} ({configuracion_texto(rival, x)})", valor_rival=numero(rival["cv"], f))
    datos["veredicto"] = x["veredicto"][c["veredicto"]].format(**datos)
    validacion = x["validacion"].format(**datos)
    validacion += " " + x["segundo" if c["puesto"] == 1 else "primero"].format(**datos)

    p1 = c["primero_2025"]
    d25 = dict(valor=numero(e["p2025"], f), puesto=c["puesto_2025"], n=c["n_2025"], unidad=unidad,
               diferencia=numero(c["diferencia_2025"], f), valor_rival=numero(p1["p2025"], f),
               rival=f"{NOMBRES[p1['modelo']]} ({configuracion_texto(p1, x)})", medida=x["medida"][f])
    prueba = x["prueba_primero" if c["puesto_2025"] == 1 else "prueba_otro"].format(**d25)

    referencias = []
    sentido = "error" if c["menor_mejor"] else "nota"
    for clave, r in c["referencias"].items():
        texto = x["referencia"].format(
            referencia=x["nombre_referencia"][clave],
            cambio=x[sentido]["sube" if r["mejora_cv"] >= 0 else "baja"].format(pct=f"{abs(r['mejora_cv']):.1f}"),
            antes=numero(r["cv"], f), ahora=numero(e["cv"], f))
        if r["mejora_2025"] is not None:
            texto += " " + x["referencia_2025"].format(
                cambio=x[sentido]["sube" if r["mejora_2025"] >= 0 else "baja"].format(pct=f"{abs(r['mejora_2025']):.1f}"),
                antes=numero(r["p2025"], f), ahora=numero(e["p2025"], f))
        if r["menor_que_variacion"]:
            texto += " " + x["referencia_en_variacion"].format(desv=numero(e["desv"], f))
        referencias.append(texto)
    if "lineal" not in c["referencias"]:
        referencias.append(x["sin_lineal"])
    # la nota solo aplica cuando la diferencia con el otro primer puesto es menor que la variación entre pruebas
    nota = x["nota_empate"] if c["diferencia"] < e["desv"] else None
    return {"validacion": validacion, "prueba": prueba, "referencias": referencias, "nota": nota}


# ---------------------------------------------------------------- matrices de confusión
def matriz(real, predicho, n: int) -> list[list[int]]:
    """Filas = lo real, columnas = lo predicho; clases 0 a n-1."""
    m = np.zeros((n, n), dtype=int)
    np.add.at(m, (np.asarray(real, dtype=int), np.asarray(predicho, dtype=int)), 1)
    return m.tolist()


def metricas_matriz(m) -> dict:
    """recall y precisión por clase, F1 macro y total. nan si una clase no tiene casos."""
    m = np.asarray(m, dtype=float)
    diag, filas, columnas = np.diag(m), m.sum(axis=1), m.sum(axis=0)
    recall = np.divide(diag, filas, out=np.full(len(m), np.nan), where=filas > 0)
    precision = np.divide(diag, columnas, out=np.full(len(m), np.nan), where=columnas > 0)
    f1 = np.divide(2 * diag, filas + columnas, out=np.zeros(len(m)), where=(filas + columnas) > 0)
    return {"recall": recall.tolist(), "precision": precision.tolist(), "f1_macro": float(f1.mean()), "total": int(m.sum())}


def porcentajes_fila(m) -> list[list[float]]:
    m = np.asarray(m, dtype=float)
    filas = m.sum(axis=1, keepdims=True)
    return (100 * np.divide(m, filas, out=np.zeros_like(m), where=filas > 0)).tolist()


def confusiones(m, n: int = 2) -> list[tuple[int, int, int]]:
    """Las n confusiones más frecuentes como (clase real, clase predicha, casos)."""
    fuera = [(i, j, int(v)) for i, fila in enumerate(m) for j, v in enumerate(fila) if i != j and v > 0]
    return sorted(fuera, key=lambda t: (-t[2], t[0], t[1]))[:n]


def errores_de_una_clase(m) -> float:
    """Porcentaje de los errores que quedan a una sola clase de distancia."""
    errores = sum(v for i, fila in enumerate(m) for j, v in enumerate(fila) if i != j)
    vecinos = sum(v for i, fila in enumerate(m) for j, v in enumerate(fila) if abs(i - j) == 1)
    return float("nan") if not errores else 100.0 * vecinos / errores


def calcular_matrices() -> dict:
    """Matrices de 2025 calculadas desde las predicciones guardadas. Necesita el panel preparado (datos/)."""
    from backend import kpis

    meta = leer_meta()
    pred = pd.read_csv(RUTA_PREDICCIONES, encoding="utf-8")

    # riesgo: mismas filas que las métricas publicadas, es decir, con la clase de la semana actual conocida («con_clase_t»)
    modelo_f2 = f"{clave_elegida(meta, 'f2')['modelo']}_final_{clave_elegida(meta, 'f2')['sisam']}_sisam"
    f2 = pred[(pred.frente == "f2") & (pred.modelo == modelo_f2)]
    panel = pd.read_csv(RUTA_PANEL, usecols=["semana", "municipio_norm", "uf", "clase_t"], encoding="utf-8")
    unido = f2.merge(panel, on=["semana", "municipio_norm", "uf"], how="left", validate="one_to_one")
    usadas = unido[unido.clase_t.notna()]
    clases = sorted(meta["clases_riesgo"]["ordinal"], key=meta["clases_riesgo"]["ordinal"].get)

    # alerta: las mismas definiciones del control del modelo (backend/kpis.py)
    f1 = clave_elegida(meta, "f1_7d")
    a = pred[(pred.frente == "f1_7d") & (pred.modelo == f"{f1['modelo']}_final_{f1['sisam']}_sisam")]
    semanal = kpis._conteos_semanales(a)
    g = semanal.sum()
    tp, pos, fp, neg = int(g.tp), int(g.pos), int(g.fp), int(g.neg)
    return {
        "anio": 2025,
        "f2": {"modelo": modelo_f2, "clases": clases, "matriz": matriz(usadas.real, usadas.predicho, len(clases)),
               "filas_2025": int(len(f2)), "filas_usadas": int(len(usadas))},
        # clases de la alerta: 0 = no hubo, 1 = hubo
        "alerta": {"matriz": [[neg - fp, fp], [pos - tp, tp]], "filas_2025": int(len(a)), "semanas": int(len(semanal))},
    }


def verificar(datos: dict, meta: dict) -> dict:
    """¿Cada matriz reproduce las métricas ya publicadas? Solo se muestra la que sí."""
    ok = {"f2": False, "alerta": False}
    try:
        m = metricas_matriz(datos["f2"]["matriz"])
        publicado = meta["modelos"]["f2"]["metricas"]["prueba_2025"]
        critico = meta["clases_riesgo"]["ordinal"]["Crítico"]
        ok["f2"] = (m["total"] == datos["f2"]["filas_usadas"]
                    and abs(m["f1_macro"] - publicado["F1_macro"]) <= TOLERANCIA
                    and abs(m["recall"][critico] - publicado["recall_critico"]) <= TOLERANCIA)
    except (KeyError, TypeError, ValueError):
        pass
    try:
        (vn, fp), (fn, vp) = datos["alerta"]["matriz"]
        publicado = meta["alerta"]["metricas_2025"]["calibrado"]
        ok["alerta"] = (abs(vp / (vp + fn) - publicado["recall"]) <= TOLERANCIA
                        and abs(fp / (fp + vn) - publicado["falsas_alarmas"]) <= TOLERANCIA / 10
                        and abs(fp / datos["alerta"]["semanas"] - publicado["falsas_alarmas_por_semana"]) <= TOLERANCIA)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    return ok


def leer_matrices(ruta=RUTA_MATRICES) -> dict | None:
    ruta = Path(ruta)
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None
