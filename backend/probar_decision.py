"""Pruebas de la capa de decisión (backend/decision.py). Uso: python backend/probar_decision.py

Usa una base temporal copiada de la semilla (no toca la base de trabajo). Imprime OK o FALLA por punto.
"""
import json
import os
import sys
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "frontend")]
_TMP = tempfile.mkdtemp(prefix="bg_decision_")
os.environ["BG_DB"] = str(Path(_TMP) / "prueba.db")
os.environ.pop("DATABASE_URL", None)

import pandas as pd  # noqa: E402

import servicio_stub as STUB  # noqa: E402
from backend import decision as D  # noqa: E402
from backend import kpis as K  # noqa: E402
from backend import servicio as S  # noqa: E402

fallas = []


def chequeo(nombre, cond, detalle=""):
    print(("OK    " if cond else "FALLA ") + nombre + (f"  {detalle}" if detalle else ""))
    if not cond:
        fallas.append(nombre)


def textos_vacios(x, ruta=""):
    """Rutas de los textos vacíos o con guion largo dentro de dicts, listas y DataFrames."""
    if isinstance(x, str):
        return [ruta] if not x.strip() or "—" in x else []
    if isinstance(x, pd.DataFrame):
        x = x.to_dict(orient="records")
    if isinstance(x, dict):
        return [r for k, v in x.items() for r in textos_vacios(v, f"{ruta}.{k}")]
    if isinstance(x, list):
        return [r for i, v in enumerate(x) for r in textos_vacios(v, f"{ruta}[{i}]")]
    return []


par = json.loads(K.RUTA_KPI.read_text(encoding="utf-8"))
sems = S.semanas_disponibles()
muestra = ["2026-08-31", sems[len(sems) // 2], sems[0]]

print("== 1. Umbrales iguales a kpis y a los JSON ==")
u = K.umbrales_control()
conf = S.confianza_modelo("2026-08-31")
um = {i["id"]: i["umbral"] for i in conf["indicadores"]}
chequeo("control: umbrales de kpis.umbrales_control()",
        um == {"control_mae_movil": round(u["mae_max"], 3), "control_recall_alerta": round(100 * u["recall_min"], 3),
               "control_falsas_alarmas": round(100 * u["fa_max"], 3)}, f"({um})")
chequeo("control: 6.752 / 32.6 / 5.15", list(um.values()) == [6.752, 32.6, 5.15])
cap = par["capacidad_de_atencion_municipios_en_alerta"]["valor"]
r = S.resumen_ejecutivo("2026-08-31")
chequeo("capacidad 70/150 de kpi_parametros.json",
        r["capacidad"] == cap["base"] and str(cap["base"]) in r["mensaje_capacidad"] and str(cap["sensibilidad"][1]) in r["mensaje_capacidad"])
chequeo("mensajes de capacidad cambian en 70 y 150", len({D._mensaje_capacidad(n).split(":")[1][:20] for n in (70, 71, 151)}) == 3)
chequeo("factor k = 1.4", u["factor_k"] == 1.4)
chequeo("stub con los mismos umbrales", [i["umbral"] for i in STUB.confianza_modelo()["indicadores"]] == list(um.values()))

print("== 2. Textos no vacíos y sin guion largo ==")
for s in muestra:
    salidas = {"resumen": S.resumen_ejecutivo(s), "top": S.top_prioridades(s, 600), "plan": S.plan_por_estado(s),
               "confianza": S.confianza_modelo(s), "post": S.resumen_post_ingesta(s)}
    vacios = textos_vacios(salidas)
    chequeo(f"textos de la semana {s}", not vacios, f"({vacios[:4]})" if vacios else "")
chequeo("estrategias completas", len(S.estrategias()) == 7 and not textos_vacios(S.estrategias())
        and all("no son una norma oficial" in e["aviso"].lower() for e in S.estrategias()))

print("== 3. Coherencia con tabla_alertas ==")
for s in sems:
    t = S.tabla_alertas(s)
    r = S.resumen_ejecutivo(s)
    p = S.plan_por_estado(s)
    n = int(t["es_alerta"].sum())
    if not (r["n_alertas"] == n == int(p["n_alertas"].sum()) and r["n_urgentes"] == int(p["urgente"].sum())
            and r["n_urgentes"] + r["n_atencion"] == n
            and int(p[["urgente", "atencion", "normal", "sin_focos", "sin_dato"]].sum().sum()) == len(t)):
        chequeo(f"coherencia {s}", False)
        break
else:
    chequeo(f"n_alertas = tabla_alertas en las {len(sems)} semanas", True)
r = S.resumen_ejecutivo("2026-08-31")
chequeo("semana modelo: 56 alertas, 47 urgentes, 9 en atención", (r["n_alertas"], r["n_urgentes"], r["n_atencion"]) == (56, 47, 9))
chequeo("semana modelo: 2,737 focos y DETER 85,829 en atención",
        r["focos_7d_total"] == 2737 and round(r["deforestacion"]["valor"]) == 85829 and r["estado_general"] == "ambar")
print("      titular:", r["titular"])
print("      estado:", r["frase_estado"])
print("      cambio:", r["cambio_vs_semana_anterior"]["texto"])
top = S.top_prioridades("2026-08-31", 10)
chequeo("top 10 ordenado", top["prioridad"].tolist() == list(range(1, 11)))
for x in top.head(3).itertuples():
    print(f"      {x.prioridad}. {x.municipio} ({x.uf}): {x.por_que}")
chequeo("explicar sin datos no inventa", "no hay" in D.explicar(None, None, None, None, "2026-08-31").lower())

print("== 4. Stub y servicio real: mismas columnas y claves ==")
s = "2026-08-31"


def claves(x):
    return {k: claves(v) for k, v in x.items()} if isinstance(x, dict) else None


for nombre, args in [("resumen_ejecutivo", (s,)), ("confianza_modelo", (s,)), ("info_base", ()), ("resumen_post_ingesta", (s,))]:
    a, b = claves(getattr(STUB, nombre)(*args)), claves(getattr(S, nombre)(*args))
    chequeo(f"{nombre}: claves", a == b, "" if a == b else f"stub={a} real={b}")
chequeo("indicadores: claves", [set(i) for i in STUB.confianza_modelo(s)["indicadores"]] == [set(i) for i in S.confianza_modelo(s)["indicadores"]])
chequeo("estrategias: claves", STUB.estrategias() == S.estrategias())
for nombre, args in [("top_prioridades", (s, 5)), ("plan_por_estado", (s,))]:
    a, b = list(getattr(STUB, nombre)(*args).columns), list(getattr(S, nombre)(*args).columns)
    chequeo(f"{nombre}: columnas", a == b, "" if a == b else f"stub={a} real={b}")
iguales = ["municipio", "uf", "focos_7d", "clase_riesgo", "prob_critico", "estado", "nivel"]
chequeo("el ejemplo del stub coincide con el real (top 10)", STUB.top_prioridades(s)[iguales].values.tolist() == top[iguales].values.tolist())
col = ["uf", "urgente", "atencion", "normal", "sin_focos", "n_alertas"]
chequeo("el ejemplo del stub coincide con el real (plan)",
        STUB.plan_por_estado(s)[col].sort_values("uf").values.tolist() == S.plan_por_estado(s)[col].sort_values("uf").values.tolist())

for nombre in ["resumen_ejecutivo", "confianza_modelo"]:
    a, b = getattr(STUB, nombre)(s), getattr(S, nombre)(s)
    chequeo(f"el ejemplo del stub coincide con el real ({nombre})", a == b, "" if a == b else str([k for k in a if a[k] != b[k]]))
chequeo("el ejemplo del stub coincide con el real (por_que)", STUB.top_prioridades(s)["por_que"].tolist() == top["por_que"].tolist())

print("== 5. Endpoints ==")
try:
    from fastapi.testclient import TestClient

    from backend.api import app

    cli = TestClient(app)
    for ruta in ["/resumen", "/prioridades?n=5", "/plan-estados", "/estrategias", "/confianza", "/base"]:
        resp = cli.get(ruta)
        chequeo(f"GET {ruta}", resp.status_code == 200 and bool(resp.json()), f"({resp.status_code})")
    chequeo("semana inexistente da 404", cli.get("/resumen?semana=2030-01-07").status_code == 404)
except ImportError as e:
    chequeo("endpoints (falta fastapi o httpx)", False, repr(e))

print("\nRESULTADO:", "TODO OK" if not fallas else f"FALLAS: {fallas}")
sys.exit(1 if fallas else 0)
