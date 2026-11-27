"""Capa de decisión: traduce los KPI y las alertas a lenguaje claro y a acciones (contrato 4.3 y 4.4).

No calcula KPI ni fija umbrales propios: usa `backend/kpis.py` (a través de `backend/servicio.py`), las tablas de la base,
`docs/fichas_kpi.json` y `docs/estrategias.json`.

Semáforo general de la semana: lo deciden solo el nivel de focos, las alertas contra la capacidad, la deforestación
reciente y la presencia de municipios urgentes. Con al menos un urgente nunca es verde; es rojo si alguno de los tres
indicadores está en rojo. La variación interanual, el riesgo INPE, el PM2.5 y el control del modelo se muestran aparte.

Regla de nivel por municipio (texto para el cliente):
- En alerta y con nivel de focos observado "Muy elevado": Urgente.
- En alerta en cualquier otro caso: Atención.
- Sin alerta: Muy elevado o Elevado pasan a Atención, Habitual a Normal, Sin focos a Sin focos.
"""
import json
from datetime import timedelta

import pandas as pd

from backend import kpis as K

RUTA_ESTRATEGIAS = K.RAIZ / "docs" / "estrategias.json"
TABLAS = ["municipios", "observaciones_semanales", "predicciones", "kpis_control", "modelos", "ingestas"]
ESTADOS_UF = {"AC": "Acre", "AM": "Amazonas", "AP": "Amapá", "MA": "Maranhão", "MT": "Mato Grosso", "PA": "Pará",
              "RO": "Rondônia", "RR": "Roraima", "TO": "Tocantins"}
COLOR_NIVEL = {"Urgente": "rojo", "Atención": "ambar", "Normal": "verde", "Sin focos": "verde", "Sin dato": "sin_dato"}
PALABRA_ESTADO = {"verde": "Normal", "ambar": "Atención", "rojo": "Urgente", "sin_dato": "Sin dato"}
ORDEN_ESTADO = {"sin_dato": 0, "verde": 1, "ambar": 2, "rojo": 3}
COLUMNAS_TOP = ["prioridad", "municipio", "uf", "estado", "nivel", "focos_7d", "clase_riesgo", "prob_critico", "accion", "por_que"]
COLUMNAS_PLAN = ["uf", "estado_nombre", "urgente", "atencion", "sin_alerta", "n_alertas", "estado", "accion_principal",
                 "avisar_a"]
# Plan de un estado sin ningún municipio en alerta
ACCION_SIN_ALERTA = "Sin alerta: seguir la rutina semanal."
# Indicadores que deciden el semáforo general (más la presencia de municipios urgentes)
KPI_SEMAFORO = {"alertas_vs_capacidad": "los municipios en alerta frente a la capacidad de atención",
                "nivel_focos": "el nivel de focos", "deforestacion_deter": "la deforestación reciente"}


def _s():
    from backend import servicio  # import tardío: servicio importa este módulo

    return servicio


# ---------------------------------------------------------------- estrategias
def estrategias() -> list[dict]:
    d = json.loads(RUTA_ESTRATEGIAS.read_text(encoding="utf-8"))
    return [{**e, "aviso": d["aviso"]} for e in d["estrategias"]]


def _por_id() -> dict:
    return {e["id"]: e for e in estrategias()}


# ---------------------------------------------------------------- niveles
def _nivel_cliente(es_alerta: bool, nivel_focos: str) -> str:
    if es_alerta:
        return "Urgente" if nivel_focos == "Muy elevado" else "Atención"
    return {"Muy elevado": "Atención", "Elevado": "Atención", "Habitual": "Normal", "Sin focos": "Sin focos"}.get(nivel_focos, "Sin dato")


def _tabla(semana: str) -> pd.DataFrame:
    """tabla_alertas del servicio con la columna `nivel` para el cliente."""
    t = _s().tabla_alertas(semana)
    t["nivel"] = [_nivel_cliente(bool(a), n) for a, n in zip(t["es_alerta"], t["nivel_focos"])]
    return t


def _accion(nivel: str, clase_riesgo, est: dict) -> str:
    """Acción inmediata según la matriz 4.4: el riesgo de fuego puede subir la acción."""
    if nivel == "Urgente" or clase_riesgo == "Crítico":
        clave = "urgente"
    elif nivel == "Atención" or clase_riesgo == "Alto":
        clave = "atencion"
    else:
        clave = {"Normal": "normal", "Sin focos": "sin_focos"}.get(nivel, "atencion")
    return est[clave]["accion_inmediata"]


def _nombre(municipio_norm: str) -> str:
    menores = {"de", "do", "da", "dos", "das", "e"}
    palabras = str(municipio_norm).lower().split()
    return " ".join(p if i and p in menores else p[:1].upper() + p[1:] for i, p in enumerate(palabras))


# ---------------------------------------------------------------- por qué
def explicar(focos_semana, focos_previos, dias_sin_lluvia, riesgo_inpe, semana) -> str:
    """Frase con las 1 o 2 causas más fuertes, solo con datos observados del municipio.

    Cada causa se puntúa frente a su referencia: p75 de focos de la temporada, 7 días sin lluvia y el corte alto del INPE.
    """
    c = K._cortes()["seca" if K._es_seca(semana) else "humeda"]
    corte_alto, corte_critico = K._kpi_par()["referencias_de_contexto"]["valor"]["riesgo_fuego_inpe"][2:4]
    causas = []  # (puntaje, clave, texto)
    if pd.notna(focos_semana) and focos_semana > 0:
        n = int(focos_semana)
        causas.append((n / c["p75"], "focos", f"tuvo {n:,} {'foco' if n == 1 else 'focos'} esta semana"))
    if pd.notna(focos_previos) and focos_previos > 0:
        n = int(focos_previos)
        causas.append((n / 4 / c["p75"], "previos", f"acumuló {n:,} {'foco' if n == 1 else 'focos'} en las 4 semanas anteriores"))
    if pd.notna(dias_sin_lluvia) and dias_sin_lluvia > 0:
        n = int(dias_sin_lluvia)
        causas.append((n / 7, "lluvia", f"lleva {n} {'día' if n == 1 else 'días'} sin lluvia"))
    if pd.notna(riesgo_inpe):
        nivel = "crítico" if riesgo_inpe > corte_critico else "alto" if riesgo_inpe > corte_alto else None
        if nivel:
            causas.append((riesgo_inpe / corte_alto, "inpe", f"el riesgo de fuego del INPE es {nivel} ({riesgo_inpe:.2f})"))
    if not causas:
        return "No hay en los datos de la semana una causa clara; el aviso viene del pronóstico del modelo."
    causas.sort(key=lambda x: x[0], reverse=True)
    fuertes = [x for x in causas if x[0] >= 1][:2] or causas[:1]
    orden = {"focos": 0, "previos": 1, "lluvia": 2, "inpe": 3}
    fuertes.sort(key=lambda x: orden[x[1]])
    frase = " y ".join(x[2] for x in fuertes)
    return frase[0].upper() + frase[1:] + "."


def _datos_causas(semana: str) -> dict:
    """(municipio, uf) -> (focos de la semana, focos de las 4 anteriores, días sin lluvia, riesgo INPE)."""
    S = _s()
    obs = S._obs_semana(semana)
    ini = str((pd.Timestamp(semana) - timedelta(weeks=4)).date())
    prev = S._q("""SELECT municipio_norm, uf, SUM(num_incendios) AS previos FROM observaciones_semanales
                   WHERE semana >= ? AND semana < ? GROUP BY municipio_norm, uf""", (ini, semana))
    prev = {(r.municipio_norm, r.uf): r.previos for r in prev.itertuples()}
    return {(r.municipio_norm, r.uf): (r.num_incendios, prev.get((r.municipio_norm, r.uf)), r.dias_sin_lluvia_nasa, r.riesgo_fuego_promedio)
            for r in obs.itertuples()}


# ---------------------------------------------------------------- prioridades y plan
def top_prioridades(semana=None, n=10) -> pd.DataFrame:
    s = _s()._sem(semana)
    t = _tabla(s).sort_values("prioridad").head(int(n))
    est = _por_id()
    datos = _datos_causas(s) if len(t) else {}
    nada = (None, None, None, None)
    filas = [dict(prioridad=int(r.prioridad), municipio=_nombre(r.municipio_norm), uf=r.uf, estado=COLOR_NIVEL[r.nivel], nivel=r.nivel,
                  focos_7d=round(float(r.focos_7d), 1), clase_riesgo=r.clase_riesgo if pd.notna(r.clase_riesgo) else "Sin dato",
                  prob_critico=None if pd.isna(r.prob_critico) else round(float(r.prob_critico), 3),
                  accion=_accion(r.nivel, r.clase_riesgo, est),
                  por_que=explicar(*datos.get((r.municipio_norm, r.uf), nada), s))
             for r in t.itertuples()]
    return pd.DataFrame(filas, columns=COLUMNAS_TOP)


def plan_por_estado(semana=None) -> pd.DataFrame:
    s = _s()._sem(semana)
    t = _tabla(s)
    est = _por_id()
    filas = []
    for uf, g in t.groupby("uf"):
        # La acción sigue solo a los municipios en alerta; el resto va en "sin_alerta".
        alerta = g["es_alerta"].astype(bool)
        urgente = int((alerta & (g["nivel"] == "Urgente")).sum())
        atencion = int((alerta & (g["nivel"] == "Atención")).sum())
        if urgente or atencion:
            e = est["urgente" if urgente else "atencion"]
            color, accion = ("rojo" if urgente else "ambar"), e["accion_inmediata"]
        else:
            e = est["normal"]
            color, accion = "verde", ACCION_SIN_ALERTA
        filas.append(dict(uf=uf, estado_nombre=ESTADOS_UF.get(uf, uf), urgente=urgente, atencion=atencion,
                          sin_alerta=int((~alerta).sum()), n_alertas=int(alerta.sum()), estado=color, accion_principal=accion,
                          avisar_a=e["quien_la_hace"]))
    d = pd.DataFrame(filas, columns=COLUMNAS_PLAN)
    return d.sort_values(["urgente", "n_alertas", "atencion"], ascending=False, kind="mergesort").reset_index(drop=True)


# ---------------------------------------------------------------- resumen
def _conteos(semana: str):
    t = _tabla(semana)
    n_al = int(t["es_alerta"].sum())
    n_urg = int((t["nivel"] == "Urgente").sum())
    focos = _s().predicciones(semana)
    return n_al, n_urg, int(round(focos["focos_7d"].sum())), int(round(focos["focos_30d"].sum()))


def _titular(n_al: int, n_urg: int) -> str:
    if n_al == 0:
        return "Ningún municipio está en alerta esta semana"
    base = f"{n_al} {'municipio necesita' if n_al == 1 else 'municipios necesitan'} atención esta semana"
    if n_urg == 0:
        return base + "; ninguno es urgente"
    return base + f"; {n_urg} {'es urgente' if n_urg == 1 else 'son urgentes'}"


def _anterior(semana: str):
    previas = [x for x in _s().semanas_disponibles() if x < semana]
    return previas[-1] if previas else None


def _cambio(semana: str, n_al: int, n_urg: int, focos7: int) -> dict:
    ant = _anterior(semana)
    if ant is None:
        return dict(semana_anterior=None, n_alertas=None, n_urgentes=None, focos_7d_total=None, texto="No hay una semana anterior para comparar.")
    a_al, a_urg, a_f7, _ = _conteos(ant)
    d_al, d_urg, d_f = n_al - a_al, n_urg - a_urg, focos7 - a_f7

    def parte(d, uno, varios):
        if d == 0:
            return f"igual número de {varios}"
        return f"{abs(d):,} {uno if abs(d) == 1 else varios} {'más' if d > 0 else 'menos'}"

    texto = f"Respecto a la semana anterior: {parte(d_al, 'municipio en alerta', 'municipios en alerta')} y {parte(d_f, 'foco esperado', 'focos esperados')}."
    return dict(semana_anterior=ant, n_alertas=d_al, n_urgentes=d_urg, focos_7d_total=d_f, texto=texto)


def _capacidad():
    c = K._kpi_par()["capacidad_de_atencion_municipios_en_alerta"]["valor"]
    return c["base"], c["sensibilidad"][1]


def _mensaje_capacidad(n_al: int) -> str:
    base, alto = _capacidad()
    inicio = f"{n_al} {'municipio' if n_al == 1 else 'municipios'} en alerta"
    if n_al <= base:
        return f"{inicio}: dentro de la capacidad de atención de {base}. Sobre {base} hay que priorizar y sobre {alto} se supera el escenario más amplio."
    if n_al <= alto:
        return f"{inicio}: supera la capacidad de atención de {base}. Atender por orden de prioridad y pedir apoyo a otros estados."
    return f"{inicio}: supera incluso el escenario más amplio de {alto}. Atender por orden de prioridad y pedir apoyo urgente a otros estados."


def _estado_general(kpis: dict, n_urgentes: int = 0):
    """(estado, frase) del semáforo general. Ver la regla en el encabezado del módulo."""
    estados = {i: kpis.get(i, {}).get("estado", "sin_dato") for i in KPI_SEMAFORO}
    peor = max(estados.values(), key=ORDEN_ESTADO.get)
    if n_urgentes and ORDEN_ESTADO[peor] < ORDEN_ESTADO["ambar"]:
        peor = "ambar"
    if peor == "sin_dato":
        return peor, "Sin dato para evaluar la situación general."
    if peor == "verde":
        return peor, "Normal: ningún municipio urgente; alertas, nivel de focos y deforestación reciente dentro de lo habitual."
    causas = [KPI_SEMAFORO[i] for i, e in estados.items() if e == peor]
    if n_urgentes:
        causas.append(f"{n_urgentes} {'municipio urgente' if n_urgentes == 1 else 'municipios urgentes'}")
    lista = causas[0] if len(causas) == 1 else ", ".join(causas[:-1]) + " y " + causas[-1]
    return peor, f"{PALABRA_ESTADO[peor]}: por {lista}."


def resumen_ejecutivo(semana=None) -> dict:
    s = _s()._sem(semana)
    kpis = {k["id"]: k for k in _s().resumen_kpis(s)}
    n_al, n_urg, f7, f30 = _conteos(s)
    estado, frase = _estado_general(kpis, n_urg)
    clases = _s().predicciones(s)["clase_riesgo"].value_counts()
    deter = kpis["deforestacion_deter"]
    if deter["valor"] is None:
        texto_deter = "Deforestación reciente: sin dato esta semana."
    else:
        texto_deter = f"Deforestación reciente: {deter['valor']:,.0f} ha en la semana. Estado: {PALABRA_ESTADO[deter['estado']].lower()}."
    hay = len(_s()._pred_semana(s)) > 0
    return dict(semana=s, titular=_titular(n_al, n_urg) if hay else f"No hay pronóstico para la semana {s}",
                estado_general=estado, frase_estado=frase, n_alertas=n_al, n_urgentes=n_urg, n_atencion=n_al - n_urg,
                capacidad=_capacidad()[0], focos_7d_total=f7, focos_30d_total=f30,
                n_riesgo_critico=int(clases.get("Crítico", 0)), n_riesgo_alto=int(clases.get("Alto", 0)),
                n_riesgo_sin_dato=int(clases.get("Sin dato", 0)),
                cambio_vs_semana_anterior=_cambio(s, n_al, n_urg, f7),
                deforestacion=dict(valor=None if deter["valor"] is None else round(float(deter["valor"]), 1), estado=deter["estado"], texto=texto_deter),
                mensaje_capacidad=_mensaje_capacidad(n_al))


# ---------------------------------------------------------------- confianza del modelo
_TITULOS = {"normal": ("verde", "Modelo al día", "Los tres indicadores están dentro de lo aceptado."),
            "vigilar": ("ambar", "Vigilar", "Algún indicador salió de lo aceptado esta semana."),
            "reentrenar recomendado": ("rojo", "Actualizar el modelo", "Un indicador lleva dos semanas seguidas fuera de lo aceptado.")}


def _fila_control(semana: str):
    k = _s()._control_df()
    k = k[k["semana_base"] <= semana]
    return None if k.empty else k.iloc[-1]


def confianza_modelo(semana=None) -> dict:
    s = _s()._sem(semana)
    u = K.umbrales_control()
    fichas = {f["id"]: f for f in json.loads(K.RUTA_FICHAS.read_text(encoding="utf-8"))}
    f = _fila_control(s)

    def indicador(id_, nombre, columna, escala, unidad, umbral, minimo, frase):
        valor = None if f is None or pd.isna(f[columna]) else float(f[columna]) * escala
        if valor is None:
            estado, texto = "sin_dato", "Sin dato: todavía faltan semanas con dato real."
        else:
            estado = "rojo" if (valor < umbral if minimo else valor > umbral) else "verde"
            texto = frase(valor, umbral)
        ficha = fichas[id_]
        return dict(id=id_, nombre=nombre, valor=None if valor is None else round(valor, 3), unidad=unidad, umbral=round(umbral, 3),
                    estado=estado, texto=texto, nombre_tecnico=ficha["nombre"], ayuda=ficha["que_mide"], accion=ficha["accion_sugerida"])

    indicadores = [
        indicador("control_mae_movil", "Error del modelo (focos de diferencia en promedio)", "mae_movil_4s", 1, "focos por municipio",
                  u["mae_max"], False, lambda v, m: f"Se equivoca en {v:.1f} focos por municipio en promedio. Error máximo aceptado: {m:.1f} focos."),
        indicador("control_recall_alerta", "Alertas acertadas", "recall_alerta", 100, "%", 100 * u["recall_min"], True,
                  lambda v, m: f"De cada 10 municipios con fuego muy alto, avisó {v / 10:.1f}. Mínimo aceptado: {m / 10:.1f}."),
        indicador("control_falsas_alarmas", "Avisos que no se confirmaron", "falsas_alarmas", 100, "%", 100 * u["fa_max"], False,
                  lambda v, m: f"Avisó sin confirmarse en {v:.1f} % de los municipios sin fuego muy alto. Máximo aceptado: {m:.2f} %."),
    ]
    if f is None:
        estado, titulo, mensaje = "sin_dato", "Sin dato", "Todavía no hay semanas suficientes con dato real para evaluar el modelo."
    else:
        estado, titulo, mensaje = _TITULOS[f["estado"]]
    return dict(semana=s, semana_evaluada=None if f is None else f["semana_base"], estado=estado, titulo=titulo, mensaje=mensaje,
                indicadores=indicadores, nota="Los indicadores se miden con semanas que ya tienen dato real.")


def parametros_control() -> dict:
    """Umbrales de control del modelo y las semanas con que se mide cada uno."""
    u = K.umbrales_control()
    return dict(mae_max=u["mae_max"], recall_min=u["recall_min"], fa_max=u["fa_max"], ventana_error=u["ventana_mae"],
                ventana_alertas=u["ventana_recall_fa"])


def metricas_frentes() -> dict:
    """Resultado de cada frente con datos de 2025, que los modelos no usaron para aprender (modelos_metadata.json)."""
    m = K._cargar()[2]["modelos"]
    f7, f30, f2 = (m[x]["metricas"]["prueba_2025"] for x in ("f1_7d", "f1_30d", "f2"))
    return dict(periodo="2025", error_7d=f7["MAE"], error_30d=f30["MAE"], f1_macro=f2["F1_macro"], recall_critico=f2["recall_critico"])


# ---------------------------------------------------------------- después de la ingesta
def resumen_post_ingesta(semana=None) -> dict:
    s = _s()._sem(semana)
    n_al, n_urg, _, _ = _conteos(s)
    cambio = None
    ant = _anterior(s)
    actual, previa = _fila_control(s), None if ant is None else _fila_control(ant)
    if actual is not None and previa is not None and actual["estado"] != previa["estado"]:
        a, b = _TITULOS[previa["estado"]][1], _TITULOS[actual["estado"]][1]
        cambio = dict(estado_anterior=a, estado_actual=b, texto=f"El estado del modelo pasó de '{a}' a '{b}'.")
    return dict(semana=s, n_alertas=n_al, n_urgentes=n_urg, titular=_titular(n_al, n_urg), cambio_estado_modelo=cambio)


# ---------------------------------------------------------------- base de datos
def info_base() -> dict:
    """Motor, registros por tabla, última semana, última ingesta y versión del modelo. Se usa si el servicio no define la suya."""
    S = _s()
    registros = {t: int(S._q(f"SELECT COUNT(*) AS n FROM {t}")["n"].iloc[0]) for t in TABLAS}
    semana = S._q("SELECT MAX(semana) AS s FROM observaciones_semanales")["s"].iloc[0]
    ing = S._q("SELECT fecha, estado, semana FROM ingestas ORDER BY id DESC LIMIT 1")
    return dict(motor="SQLite", registros=registros, ultima_semana=semana,
                ultima_ingesta=None if ing.empty else ing.iloc[0].to_dict(), version_modelo=S.info_modelo()["version"])
