"""Servicio de ejemplo (stub) con el mismo contrato que backend/servicio.py.

Deriva todo de archivos existentes del repositorio. Las cifras son aproximadas:
sirve para que la interfaz funcione antes de tener el servicio real.
Estado de ingesta en memoria (se pierde al reiniciar).
"""
from __future__ import annotations

import io
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from backend import kpis as K  # noqa: E402  funciones puras: mismos KPI y umbrales que el servicio real
from backend.decision import ACCION_SIN_ALERTA, metricas_frentes, parametros_control  # noqa: E402,F401
F_PRED = RAIZ / "resultados" / "avanzado_predicciones_2025.csv"
F_PANEL = RAIZ / "datos" / "datasets_eda" / "dataset_panel_semanal_COMPLETO.csv"
F_PARAM = RAIZ / "datos" / "datasets_preparation" / "kpi_parametros.json"
F_META = RAIZ / "ia_models" / "modelos_metadata.json"
F_FICHAS = RAIZ / "docs" / "fichas_kpi.json"

CLASES = ["Bajo", "Moderado", "Alto", "Crítico"]
SIN_DATO = "Sin dato"

_PARAM = json.loads(F_PARAM.read_text(encoding="utf-8"))
_META = json.loads(F_META.read_text(encoding="utf-8"))
_K = float(_META["alerta"]["factor_k"])
_CORTES = _PARAM["nivel_focos_municipio_semana"]["valor"]["cortes_por_temporada"]
_CAP = _PARAM["capacidad_de_atencion_municipios_en_alerta"]["valor"]
_FILAS_HIST: list[dict] = []
_EXTRA: dict[str, pd.DataFrame] = {}


# ----------------------------------------------------------------- carga
def _cargar_base() -> pd.DataFrame:
    p = pd.read_csv(F_PRED)
    f7 = p[(p.frente == "f1_7d") & (p.modelo == "lgbm_final_sin_sisam")]
    f30 = p[(p.frente == "f1_30d") & (p.modelo == "xgb_final_con_sisam")]
    f2 = p[(p.frente == "f2") & (p.modelo == "rf_final_sin_sisam")]
    k = ["semana", "municipio_norm", "uf"]
    b = f7[k + ["real", "predicho"]].rename(columns={"real": "focos_real_7d", "predicho": "focos_7d"})
    b = b.merge(f30[k + ["predicho"]].rename(columns={"predicho": "focos_30d"}), on=k, how="left")
    b = b.merge(f2[k + ["real", "predicho"]].rename(columns={"real": "clase_real", "predicho": "clase_idx"}),
                on=k, how="left")
    pan = pd.read_csv(F_PANEL, usecols=["municipio_norm", "uf", "lat", "lon"]).drop_duplicates(
        ["municipio_norm", "uf"])
    b = b.merge(pan, on=["municipio_norm", "uf"], how="left")
    b["focos_30d"] = b["focos_30d"].fillna(b["focos_7d"] * 4.3)
    return b


_BASE = _cargar_base()
_PANEL = pd.read_csv(F_PANEL, usecols=["semana", "municipio_norm", "uf", "num_incendios", "riesgo_fuego_promedio",
                                       "pm2_5_reanalise", "deter_area_ha"])


def _todo() -> pd.DataFrame:
    if not _EXTRA:
        return _BASE
    return pd.concat([_BASE] + list(_EXTRA.values()), ignore_index=True)


def _cortes(semana: str) -> dict:
    mes = int(semana[5:7])
    return _CORTES["seca" if 7 <= mes <= 11 else "humeda"]


def _nivel(focos_aj: pd.Series, semana: str) -> pd.Series:
    c = _cortes(semana)
    return pd.Series(np.select([focos_aj < 0.5, focos_aj <= c["p50"], focos_aj <= c["p75"]],
                               ["Sin focos", "Habitual", "Elevado"], "Muy elevado"), index=focos_aj.index)


def _probs(idx: pd.Series) -> pd.DataFrame:
    """Probabilidades aproximadas a partir de la clase predicha (el stub no tiene las reales)."""
    out = np.full((len(idx), 4), np.nan)
    for i, c in enumerate(idx.to_numpy()):
        if np.isnan(c):
            continue
        c = int(c)
        w = np.array([0.7 if j == c else (0.2 if abs(j - c) == 1 else 0.03) for j in range(4)])
        out[i] = w / w.sum()
    return pd.DataFrame(out, columns=["prob_bajo", "prob_moderado", "prob_alto", "prob_critico"], index=idx.index)


# ------------------------------------------------------------- semanas
def semanas_disponibles() -> list[str]:
    return sorted(_todo()["semana"].unique())


def ultima_semana() -> str:
    return semanas_disponibles()[-1]


def _sem(semana: str | None) -> str:
    return semana or ultima_semana()


# --------------------------------------------------------- predicciones
def predicciones(semana, uf=None) -> pd.DataFrame:
    d = _todo()
    d = d[d.semana == _sem(semana)].copy()
    if uf:
        d = d[d.uf == uf]
    d["clase_riesgo"] = d["clase_idx"].map(dict(enumerate(CLASES))).fillna(SIN_DATO)
    d = pd.concat([d, _probs(d["clase_idx"])], axis=1)
    d["es_alerta"] = _K * d["focos_7d"] > _cortes(_sem(semana))["p75"]
    d["focos_7d"] = d["focos_7d"].round(2)
    d["focos_30d"] = d["focos_30d"].round(2)
    cols = ["municipio_norm", "uf", "lat", "lon", "focos_7d", "focos_30d", "clase_riesgo", "prob_bajo",
            "prob_moderado", "prob_alto", "prob_critico", "es_alerta", "focos_real_7d"]
    return d[cols].reset_index(drop=True)


def tabla_alertas(semana) -> pd.DataFrame:
    s = _sem(semana)
    d = predicciones(s)
    d["nivel_focos"] = _nivel(_K * d["focos_7d"], s)
    d = d.sort_values(["es_alerta", "focos_7d"], ascending=False).reset_index(drop=True)
    d["prioridad"] = np.arange(1, len(d) + 1)
    d["prob_critico"] = d["prob_critico"].round(3)
    return d[["municipio_norm", "uf", "nivel_focos", "focos_7d", "focos_30d", "clase_riesgo",
              "prob_critico", "es_alerta", "prioridad"]]


def serie_real_vs_predicho(uf=None) -> pd.DataFrame:
    d = _todo()
    if uf:
        d = d[d.uf == uf]
    g = d.groupby("semana").agg(real_7d=("focos_real_7d", "sum"), pred_7d=("focos_7d", "sum"),
                                n_real=("focos_real_7d", "count")).reset_index()
    g.loc[g.n_real == 0, "real_7d"] = np.nan
    return g[["semana", "real_7d", "pred_7d"]]


# ------------------------------------------------------------- contexto
def contexto(semana) -> pd.DataFrame:
    s = _sem(semana)
    pan = _PANEL[_PANEL.semana <= s]
    if pan.empty:
        return pd.DataFrame(columns=["uf", "riesgo_fuego_promedio", "pm2_5", "deter_area_ha"])
    ref = pan.semana.max()  # semana más cercana con dato
    d = pan[pan.semana == ref].groupby("uf").agg(
        riesgo_fuego_promedio=("riesgo_fuego_promedio", "mean"), pm2_5=("pm2_5_reanalise", "mean"),
        deter_area_ha=("deter_area_ha", "sum")).reset_index()
    return d


def umbrales_contexto() -> dict:
    """EXTRA al contrato: umbrales para la página de Contexto."""
    ref = _PARAM["referencias_de_contexto"]["valor"]
    p75, p90 = K.umbrales_deter()
    return {
        "riesgo_fuego": {"cortes": ref["riesgo_fuego_inpe"], "clases": ["Mínimo", "Bajo", "Medio", "Alto", "Crítico"],
                         "fuente": _PARAM["referencias_de_contexto"]["fuente"]},
        "pm2_5": {"ambar": ref["pm2_5_oms_ug_m3"], "rojo": ref["pm2_5_conama_pi1_ug_m3"],
                  "unidad": "µg/m³", "fuente": "Guía OMS y estándar nacional PI-1"},
        "deter": {"ambar": float(p75), "rojo": float(p90), "unidad": "ha por semana (suma de los estados)",
                  "fuente": "P75 y P90 del área semanal DETER en 2022 a 2024 (solo entrenamiento)"},
    }


# ------------------------------------------------------------------ KPI
def _umbrales() -> dict:
    """Umbrales de control: los de las ventanas móviles del metadato."""
    return dict(_META["kpi_control"]["ventanas_moviles"]["umbrales"])


def _control_df() -> pd.DataFrame:
    d = _todo().dropna(subset=["focos_real_7d"])
    return K.kpis_control(d.rename(columns={"semana": "semana_base", "focos_real_7d": "real", "focos_7d": "predicho"})
                          [["semana_base", "real", "predicho"]])


def kpis_control() -> pd.DataFrame:
    k = _control_df()
    k["estado"] = np.where(k["estado"] == "normal", "dentro", "fuera")
    return k


def estado_modelo() -> dict:
    k = kpis_control()
    umb = _umbrales()
    if k.empty:
        return dict(estado="sin_dato", mensaje="Aún no hay semanas con dato real para evaluar el modelo.",
                    semanas_fuera_umbral=0, umbrales=umb)
    n = int((k.tail(4).estado == "fuera").sum())
    if n >= 2:
        est, msg = "reentrenar", "Reentrenar recomendado: 2 o más de las últimas 4 semanas fuera de umbral."
    elif n == 1:
        est, msg = "vigilancia", "En vigilancia: 1 de las últimas 4 semanas fuera de umbral."
    else:
        est, msg = "estable", "Modelo estable: las últimas 4 semanas dentro de los umbrales."
    return dict(estado=est, mensaje=msg, semanas_fuera_umbral=n, umbrales=umb)


def resumen_kpis(semana) -> list[dict]:
    s = _sem(semana)
    pred = predicciones(s)
    obs = _PANEL[_PANEL.semana == s]
    res = K.kpis_resultado(obs, pred[["focos_7d"]].assign(semana_base=s), _PANEL[_PANEL.semana <= s], s)
    for x in res:
        if x.get("umbral_ambar") is None:
            x["umbral_ambar"] = x["umbral_rojo"]
    k = _control_df()
    k = k[k.semana_base <= s]
    return res + K.tarjetas_control(k.iloc[-1] if len(k) else None)


# --------------------------------------------------------------- fichas
def fichas() -> list:
    return json.loads(F_FICHAS.read_text(encoding="utf-8"))


# --------------------------------------------------------------- ingesta
REQ = ["semana", "municipio_norm", "uf", "num_incendios"]


def _leer(archivo_bytes: bytes) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(archivo_bytes))


def validar_semana(archivo_bytes, nombre) -> dict:
    m: list[str] = []
    try:
        d = _leer(archivo_bytes)
    except Exception as e:  # noqa: BLE001
        return dict(ok=False, mensajes=[f"ERROR: no se pudo leer el CSV ({e})."])
    falt = [c for c in REQ if c not in d.columns]
    if falt:
        return dict(ok=False, mensajes=[f"ERROR: faltan columnas obligatorias: {', '.join(falt)}."])
    m.append(f"OK: columnas obligatorias presentes ({', '.join(REQ)}).")
    ok = True
    sem = d.semana.astype(str).unique()
    if len(sem) != 1:
        ok = False
        m.append(f"ERROR: el archivo debe tener una sola semana y trae {len(sem)}.")
    else:
        try:
            dt = datetime.strptime(sem[0], "%Y-%m-%d").date()
            if dt.weekday() != 0:
                ok = False
                m.append(f"ERROR: la semana {sem[0]} no es lunes.")
            elif sem[0] <= ultima_semana():
                ok = False
                m.append(f"ERROR: la semana {sem[0]} no es posterior a la última cargada ({ultima_semana()}).")
            else:
                m.append(f"OK: semana {sem[0]} es lunes y posterior a la última cargada.")
        except ValueError:
            ok = False
            m.append("ERROR: la columna semana debe tener formato AAAA-MM-DD.")
    if pd.to_numeric(d.num_incendios, errors="coerce").isna().any():
        ok = False
        m.append("ERROR: num_incendios tiene valores no numéricos o vacíos.")
    elif (pd.to_numeric(d.num_incendios) < 0).any():
        ok = False
        m.append("ERROR: num_incendios tiene valores negativos.")
    else:
        m.append("OK: num_incendios numérico y no negativo.")
    if d.duplicated(["municipio_norm", "uf"]).any():
        ok = False
        m.append("ERROR: hay municipios duplicados en la semana.")
    desc = set(zip(d.municipio_norm, d.uf)) - set(zip(_BASE.municipio_norm, _BASE.uf))
    if desc:
        m.append(f"AVISO: {len(desc)} municipios no conocidos se ignoran.")
    pct = len(set(zip(d.municipio_norm, d.uf)) & set(zip(_BASE.municipio_norm, _BASE.uf))) / _BASE[["municipio_norm", "uf"]].drop_duplicates().shape[0]
    if pct < 0.5:
        m.append(f"AVISO: el archivo cubre solo {pct:.0%} de los municipios; el resto usa la última proyección.")
    return dict(ok=ok, mensajes=m)


def _registrar(semana: str, nuevos: pd.DataFrame | None, modo: str) -> dict:
    ult = _todo()
    prev = ult[ult.semana == ult.semana.max()].copy()
    rng = np.random.default_rng(int(semana.replace("-", "")))
    if nuevos is not None:
        obs = nuevos.set_index(["municipio_norm", "uf"]).num_incendios
        o = prev.set_index(["municipio_norm", "uf"]).index.map(lambda k: obs.get(k, np.nan))
        base = pd.Series(np.asarray(o, dtype=float), index=prev.index)
        prev["focos_7d"] = np.where(base.notna(), 0.6 * base + 0.4 * prev["focos_7d"], prev["focos_7d"])
    else:
        prev["focos_7d"] = prev["focos_7d"] * rng.lognormal(0, 0.35, len(prev))
    prev["focos_30d"] = prev["focos_7d"] * 4.3
    prev["semana"] = semana
    prev["focos_real_7d"] = np.nan
    prev["clase_real"] = np.nan
    _EXTRA[semana] = prev
    n = int(predicciones(semana).es_alerta.sum())
    _FILAS_HIST.append(dict(momento=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), semana=semana,
                            modo=modo, n_alertas=n))
    return dict(ok=True, mensaje=f"Semana {semana} cargada y proyectada: {n} municipios en alerta.",
                semana=semana, n_alertas=n)


def ingestar_y_predecir(archivo_bytes, nombre) -> dict:
    v = validar_semana(archivo_bytes, nombre)
    if not v["ok"]:
        return dict(ok=False, mensaje="El archivo no pasó la validación.", semana=None, n_alertas=0)
    d = _leer(archivo_bytes)
    return _registrar(str(d.semana.iloc[0]), d, f"archivo: {nombre}")


def simular_siguiente_semana() -> dict:
    s = (date.fromisoformat(ultima_semana()) + timedelta(days=7)).isoformat()
    return _registrar(s, None, "simulación")


def historial_ingestas() -> pd.DataFrame:
    """EXTRA al contrato: historial de ingestas de esta ejecución."""
    return pd.DataFrame(_FILAS_HIST, columns=["momento", "semana", "modo", "n_alertas"])


# ------------------------------------------------- capa de decisión (contrato 4.3 de la entrega final)
# Datos de EJEMPLO fijos, tomados de la semana 2026-08-31 de la base de demostración. No cambian con la semana pedida.
F_ESTRATEGIAS = RAIZ / "docs" / "estrategias.json"
SEMANA_EJEMPLO = "2026-08-31"


def estrategias() -> list[dict]:
    d = json.loads(F_ESTRATEGIAS.read_text(encoding="utf-8"))
    return [{**e, "aviso": d["aviso"]} for e in d["estrategias"]]


def resumen_ejecutivo(semana=None) -> dict:
    return {
        "semana": SEMANA_EJEMPLO,
        "titular": "56 municipios necesitan atención esta semana; 47 son urgentes",
        "estado_general": "ambar",
        "frase_estado": "Atención: por la deforestación reciente y 47 municipios urgentes.",
        "n_alertas": 56,
        "n_urgentes": 47,
        "n_atencion": 9,
        "capacidad": 70,
        "focos_7d_total": 2737,
        "focos_30d_total": 10882,
        "n_riesgo_critico": 234,
        "n_riesgo_alto": 122,
        "n_riesgo_sin_dato": 0,
        "cambio_vs_semana_anterior": {"semana_anterior": "2026-08-24", "n_alertas": 3, "n_urgentes": 6, "focos_7d_total": -723,
                                      "texto": "Respecto a la semana anterior: 3 municipios en alerta más y 723 focos esperados menos."},
        "deforestacion": {"valor": 85829.1, "estado": "ambar",
                          "texto": "Deforestación reciente: 85,829 ha en la semana. Estado: atención."},
        "mensaje_capacidad": "56 municipios en alerta: dentro de la capacidad de atención de 70. Sobre 70 hay que priorizar y sobre 150 se supera el escenario más amplio.",
    }


# prioridad, municipio, uf, estado, nivel, focos_7d, clase_riesgo, prob_critico, por_que
_TOP = [
    (1, "Altamira", "PA", 176.7, "Moderado", 0.053, "Tuvo 101 focos esta semana y acumuló 679 focos en las 4 semanas anteriores."),
    (2, "Apui", "AM", 167.6, "Moderado", 0.012, "Tuvo 115 focos esta semana y acumuló 706 focos en las 4 semanas anteriores."),
    (3, "Novo Aripuana", "AM", 166.4, "Moderado", 0.017, "Tuvo 232 focos esta semana y acumuló 262 focos en las 4 semanas anteriores."),
    (4, "Sao Felix do Xingu", "PA", 165.8, "Alto", 0.077, "Tuvo 126 focos esta semana y acumuló 383 focos en las 4 semanas anteriores."),
    (5, "Jacareacanga", "PA", 141.6, "Moderado", 0.034, "Tuvo 108 focos esta semana y acumuló 352 focos en las 4 semanas anteriores."),
    (6, "Itaituba", "PA", 109.3, "Moderado", 0.018, "Tuvo 92 focos esta semana y acumuló 491 focos en las 4 semanas anteriores."),
    (7, "Colniza", "MT", 78.6, "Moderado", 0.018, "Tuvo 31 focos esta semana y acumuló 501 focos en las 4 semanas anteriores."),
    (8, "Novo Progresso", "PA", 69.1, "Moderado", 0.050, "Tuvo 53 focos esta semana y acumuló 310 focos en las 4 semanas anteriores."),
    (9, "Labrea", "AM", 58.9, "Bajo", 0.030, "Tuvo 68 focos esta semana y acumuló 153 focos en las 4 semanas anteriores."),
    (10, "Autazes", "AM", 55.2, "Alto", 0.094, "Tuvo 92 focos esta semana y acumuló 81 focos en las 4 semanas anteriores."),
]


def top_prioridades(semana=None, n=10) -> pd.DataFrame:
    accion = {e["nivel"]: e["accion_inmediata"] for e in estrategias()}
    filas = [dict(prioridad=p, municipio=m, uf=uf, estado="rojo", nivel="Urgente", focos_7d=f, clase_riesgo=c,
                  prob_critico=pc, accion=accion["Urgente"], por_que=q) for p, m, uf, f, c, pc, q in _TOP[:n]]
    return pd.DataFrame(filas, columns=["prioridad", "municipio", "uf", "estado", "nivel", "focos_7d", "clase_riesgo",
                                        "prob_critico", "accion", "por_que"])


# uf, nombre, urgente, atencion (solo municipios en alerta), sin_alerta, color del estado
_PLAN = [("AM", "Amazonas", 18, 1, 43, "rojo"), ("PA", "Pará", 17, 4, 123, "rojo"), ("AC", "Acre", 5, 0, 17, "rojo"),
         ("MT", "Mato Grosso", 3, 3, 84, "rojo"), ("RO", "Rondônia", 3, 1, 48, "rojo"), ("AP", "Amapá", 1, 0, 15, "rojo"),
         ("MA", "Maranhão", 0, 0, 107, "verde"), ("RR", "Roraima", 0, 0, 15, "verde"), ("TO", "Tocantins", 0, 0, 35, "verde")]


def plan_por_estado(semana=None) -> pd.DataFrame:
    est = {e["nivel"]: e for e in estrategias()}
    nivel = {"rojo": "Urgente", "ambar": "Atención", "verde": "Normal"}
    filas = [dict(uf=uf, estado_nombre=nombre, urgente=u, atencion=a, sin_alerta=sa, n_alertas=u + a, estado=color,
                  accion_principal=est[nivel[color]]["accion_inmediata"] if u + a else ACCION_SIN_ALERTA,
                  avisar_a=est[nivel[color]]["quien_la_hace"])
             for uf, nombre, u, a, sa, color in _PLAN]
    return pd.DataFrame(filas)


def confianza_modelo(semana=None) -> dict:
    fich = {f["id"]: f for f in json.loads(F_FICHAS.read_text(encoding="utf-8"))}
    p = parametros_control()
    d = {
        "semana": SEMANA_EJEMPLO,
        "semana_evaluada": "2026-08-24",
        "estado": "verde",
        "titulo": "Modelo al día",
        "mensaje": "Los tres indicadores están dentro de lo aceptado.",
        "indicadores": [
            {"id": "control_mae_movil", "nombre": "Error del modelo (focos de diferencia en promedio)", "valor": 3.548,
             "unidad": "focos por municipio", "umbral": round(p["mae_max"], 3), "estado": "verde",
             "texto": f"Se equivoca en 3.5 focos por municipio en promedio. Error máximo aceptado: {p['mae_max']:.1f} focos."},
            {"id": "control_recall_alerta", "nombre": "Alertas acertadas", "valor": 57.143, "unidad": "%",
             "umbral": round(100 * p["recall_min"], 3), "estado": "verde",
             "texto": f"De cada 10 municipios con fuego muy alto, avisó 5.7. Mínimo aceptado: {10 * p['recall_min']:.1f}."},
            {"id": "control_falsas_alarmas", "nombre": "Avisos que no se confirmaron", "valor": 1.153, "unidad": "%",
             "umbral": round(100 * p["fa_max"], 3), "estado": "verde",
             "texto": f"Avisó sin confirmarse en 1.2 % de los municipios sin fuego muy alto. Máximo aceptado: {100 * p['fa_max']:.2f} %."},
        ],
        "nota": "Los indicadores se miden con semanas que ya tienen dato real.",
    }
    for i in d["indicadores"]:
        f = fich[i["id"]]
        i.update(nombre_tecnico=f["nombre"], ayuda=f["que_mide"], accion=f["accion_sugerida"])
    return d


def resumen_post_ingesta(semana=None) -> dict:
    r = resumen_ejecutivo(semana)
    return {"semana": r["semana"], "n_alertas": r["n_alertas"], "n_urgentes": r["n_urgentes"], "titular": r["titular"],
            "cambio_estado_modelo": None}


def metadata_modelos() -> dict:
    return _META


def info_base() -> dict:
    return {
        "motor": "SQLite (ejemplo)",
        "registros": {"municipios": 543, "observaciones_semanales": 132492, "predicciones": 19548, "kpis_control": 35,
                      "modelos": 3, "ingestas": 36},
        "ultima_semana": SEMANA_EJEMPLO,
        "ultima_ingesta": {"fecha": "2026-11-12 12:50:15", "estado": "aceptada", "semana": SEMANA_EJEMPLO},
        "version_modelo": _META["version_modelos"],
    }


# ---------------------------------------------------------------- resumen, municipio e incidentes (sin base: vacío)
def resumen_semanas() -> pd.DataFrame:
    filas = []
    for s in semanas_disponibles():
        r = resumen_ejecutivo(s)
        filas.append(dict(semana=s, n_alertas=r["n_alertas"], n_urgentes=r["n_urgentes"],
                          n_atencion=r.get("n_atencion", r["n_alertas"] - r["n_urgentes"]), focos_7d=r["focos_7d_total"],
                          deter_ha=r["deforestacion"]["valor"], estado_general=r["estado_general"]))
    return pd.DataFrame(filas, columns=["semana", "n_alertas", "n_urgentes", "n_atencion", "focos_7d", "deter_ha",
                                        "estado_general"])


def historial_municipio(municipio, uf) -> pd.DataFrame:
    return pd.DataFrame(columns=["semana", "focos_7d", "focos_30d", "nivel", "es_alerta", "clase_riesgo"])


def tipos_incidente() -> list[str]:
    return []


def registrar_incidente(municipio, uf, tipo, nota="", semana_referencia=None) -> dict:
    return dict(ok=False, mensaje="El servicio de ejemplo no guarda avisos.", id=None)


def listar_incidentes(estado=None, limite=100, municipio=None, uf=None) -> pd.DataFrame:
    return pd.DataFrame(columns=["id", "creado_en", "municipio_norm", "municipio", "uf", "tipo", "nota", "estado",
                                 "atendido_en", "semana_referencia"])


def marcar_atendido(id) -> dict:  # noqa: A002
    return dict(ok=False, mensaje="El servicio de ejemplo no guarda avisos.")


def contar_incidentes_abiertos() -> int:
    return 0
