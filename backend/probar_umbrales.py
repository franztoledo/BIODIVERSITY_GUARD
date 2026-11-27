"""Prueba de coherencia de umbrales: fichas, kpis.py, resumen_kpis, páginas y metadato dicen lo mismo.

Uso: python backend/probar_umbrales.py
Usa una base temporal copiada de la semilla (no toca la base de trabajo). También falla si reaparece un umbral antiguo,
si el cuadro de umbrales tiene menos de 10 filas o si hay emojis en frontend/.
"""
import html
import json
import os
import re
import sys
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "frontend")]
_TMP = tempfile.mkdtemp(prefix="bg_umbrales_")
os.environ["BG_DB"] = str(Path(_TMP) / "prueba.db")
os.environ.pop("DATABASE_URL", None)
os.environ.pop("BG_SERVICIO", None)

from streamlit.testing.v1 import AppTest  # noqa: E402

import servicio_stub as STUB  # noqa: E402
from backend import kpis as K  # noqa: E402
from backend import servicio as S  # noqa: E402
from paginas import indicadores as IND  # noqa: E402

fallas = []


def chequeo(nombre, cond, detalle=""):
    print(("OK    " if cond else "FALLA ") + nombre + (f"  {detalle}" if detalle else ""))
    if not cond:
        fallas.append(nombre)


def numeros(texto):
    """Números de un rango de la ficha, sin las etiquetas (p75), (p90) ni la unidad ug/m3."""
    limpio = re.sub(r"\(p\d+\)|ug/m3", "", texto)
    return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", limpio)]


par = json.loads(K.RUTA_KPI.read_text(encoding="utf-8"))
meta = json.loads(K.RUTA_META.read_text(encoding="utf-8"))
fichas = {f["id"]: f for f in json.loads(K.RUTA_FICHAS.read_text(encoding="utf-8"))}
ref = par["referencias_de_contexto"]["valor"]
cap = par["capacidad_de_atencion_municipios_en_alerta"]["valor"]
inpe = ref["riesgo_fuego_inpe"]
p75, p90 = K.umbrales_deter()
u = K.umbrales_control()

# (límite ámbar, límite rojo) según los JSON y kpis.py: nada se teclea aquí
LIMITES = {
    "nivel_focos": (K.NIVEL_VERDE_MAX_PCT, K.NIVEL_AMBAR_MAX_PCT),
    "alertas_vs_capacidad": (cap["base"], cap["sensibilidad"][1]),
    "variacion_interanual": (K.INTERANUAL_AMBAR_PCT, par["variacion_interanual_de_focos"]["valor"]["referencia_pct"]),
    "anticipacion_alerta": (par["anticipacion_minima"]["valor"]["dias"],) * 2,
    "riesgo_fuego_inpe": (inpe[1], inpe[2]),
    "calidad_aire_pm25": (ref["pm2_5_oms_ug_m3"], ref["pm2_5_conama_pi1_ug_m3"]),
    "deforestacion_deter": (round(p75, 1), round(p90, 1)),
    "control_mae_movil": (u["mae_max"],) * 2,
    "control_recall_alerta": (u["recall_min"],) * 2,
    "control_falsas_alarmas": (u["fa_max"],) * 2,
}

print("== 1. Metadato, kpis.py y stub ==")
vm = meta["kpi_control"]["ventanas_moviles"]["umbrales"]
finales = tuple(meta["kpi_control"][c]["final"] for c in ("mae_movil_4_semanas_maximo", "recall_alerta_minimo", "tasa_falsas_alarmas_maximo"))
de_ventanas = (vm["mae_movil_max"], vm["recall_alerta_min"], vm["falsas_alarmas_max"])
chequeo("metadato: final = ventanas_moviles", finales == de_ventanas, f"({finales})")
regla = meta["kpi_control"]["regla"]
vent = meta["kpi_control"]["ventanas_moviles"]
chequeo("metadato: la regla describe las ventanas y los umbrales actuales",
        all(str(x) in regla for x in de_ventanas) and f"ventanas de {vent['ventana_mae_semanas']} semanas" in regla
        and f"ventanas de {vent['ventana_recall_falsas_alarmas_semanas']} semanas" in regla and "desviacion" not in regla)
chequeo("kpis.umbrales_control = ventanas_moviles", (u["mae_max"], u["recall_min"], u["fa_max"]) == de_ventanas)
chequeo("stub._umbrales = ventanas_moviles", STUB._umbrales() == vm)
chequeo("parametros_control = ventanas_moviles",
        tuple(S.parametros_control()[c] for c in ("mae_max", "recall_min", "fa_max")) == de_ventanas)

print("== 2. Fichas ==")
chequeo("10 fichas, una por cada KPI", set(fichas) == set(LIMITES), f"({len(fichas)})")
for i, (ambar, rojo) in LIMITES.items():
    um = fichas[i]["umbral"]
    n_verde, n_ambar, n_rojo = (numeros(um[c]) for c in ("verde", "ambar", "rojo"))
    a, r = (float(f"{x:.0f}") if i == "deforestacion_deter" else float(x) for x in (ambar, rojo))
    if i in ("anticipacion_alerta",) or i.startswith("control_"):
        ok = n_verde == [a] and n_rojo == [r] and n_ambar == []
    else:
        base_ambar = a + 1 if i == "alertas_vs_capacidad" else a  # municipios enteros: "De 71 a 150"
        ok = n_verde == [a] and n_ambar == [base_ambar, r] and n_rojo == [r]
    chequeo(f"ficha {i}", ok, f"(verde {n_verde}, ámbar {n_ambar}, rojo {n_rojo}; esperado {a} y {r})")

print("== 3. resumen_kpis (servicio real y stub) ==")
for nombre, sv, semana in [("real", S, "2026-08-31"), ("stub", STUB, STUB.ultima_semana())]:
    kpis = {k["id"]: k for k in sv.resumen_kpis(semana)}
    chequeo(f"{nombre}: mismos 10 KPI que las fichas", set(kpis) == set(fichas))
    for i, (ambar, rojo) in LIMITES.items():
        k = kpis.get(i)
        if k is None:
            continue
        escala = 100 if i in ("control_recall_alerta", "control_falsas_alarmas") else 1  # el resumen da el porcentaje
        esperado = (rojo * escala,) * 2 if i == "anticipacion_alerta" else (ambar * escala, rojo * escala)
        obtenido = (k["umbral_ambar"], k["umbral_rojo"])
        chequeo(f"{nombre}: umbrales de {i}", all(abs(x - y) < 1e-6 for x, y in zip(obtenido, esperado)), f"({obtenido})")

print("== 4. Sentido de los límites (valor justo en el borde) ==")
for i, estricto in [("nivel_focos", False), ("alertas_vs_capacidad", False), ("variacion_interanual", False),
                    ("riesgo_fuego_inpe", True), ("calidad_aire_pm25", False), ("deforestacion_deter", False)]:
    a, r = LIMITES[i]
    e = lambda v: K._estado(v, a, r, estricto)  # noqa: E731
    d = 1e-6 * max(a, 1)
    en_a = "ambar" if estricto else "verde"  # INPE: "Menor a 0.4" es verde, así que 0.4 ya es ámbar
    chequeo(f"bordes de {i}", (e(a - d), e(a), e(a + d), e(r), e(r + d)) == ("verde", en_a, "ambar", "ambar", "rojo"))

print("== 5. Cuadro «De dónde salen los umbrales» ==")
filas = IND.filas_cuadro(fichas)
chequeo("el cuadro tiene al menos 10 filas", len(filas) >= 10, f"({len(filas)})")
chequeo("rangos del cuadro iguales a las fichas",
        all((x["verde"], x["ambar"], x["rojo"]) == tuple(fichas[x["id"]]["umbral"][c] for c in ("verde", "ambar", "rojo")) for x in filas))
sin_origen = [x["id"] for x in filas if x["origen"] == "Sin dato de origen"]
print("      KPI sin dato de origen:", sin_origen or "ninguno")
for x in filas:
    print(f"      {x['id']:<24} {x['origen']}")
chequeo("una ficha sin base completa no se inventa",
        IND.origen({"id": "x", "base_del_umbral": {"dato pasado": "algo"}}) == "Sin dato de origen")
supuestos = ["nivel_focos", "alertas_vs_capacidad", "variacion_interanual", "anticipacion_alerta"]
chequeo("los supuestos dicen «supuesto del equipo»",
        all("supuesto del equipo" in fichas[i]["base_del_umbral"]["experiencia del negocio"] for i in supuestos))

print("== 6. Páginas ==")


def abrir(titulo):
    at = AppTest.from_file(str(RAIZ / "frontend" / "app.py"), default_timeout=600)
    at.run()
    at.session_state["pagina"] = titulo
    at.run()
    texto = " ".join(str(x.value) for tipo in ("markdown", "caption", "subheader") for x in getattr(at, tipo))
    return at, html.unescape(texto)


at, texto = abrir("Indicadores")
chequeo("Indicadores abre sin errores", not at.exception and not at.error)
faltan = [(i, c) for i, f in fichas.items() for c, t in f["umbral"].items() if t not in texto]
chequeo("Indicadores muestra los rangos exactos de las 10 fichas", not faltan, f"({faltan[:3]})" if faltan else "")
tablas = [m for m in (str(x.value) for x in at.markdown) if "<table" in m]
chequeo("la tabla en pantalla tiene al menos 10 filas", any(t.count("<tr") - 1 >= 10 for t in tablas))
at, texto = abrir("Confianza del modelo")
chequeo("Confianza abre sin errores", not at.exception and not at.error)
pc = S.parametros_control()
for frase in (f"máximo {u['mae_max']:.3f}. Se mide con las últimas {pc['ventana_error']} semanas",
              f"mínimo {u['recall_min']:.3f}. Se mide con las últimas {pc['ventana_alertas']} semanas",
              f"máximo {u['fa_max']:.4f}. Se mide con las últimas {pc['ventana_alertas']} semanas"):
    chequeo(f"Confianza: «{frase}»", frase in texto)
at, texto = abrir("Ayuda")
decisores = ("nivel_focos", "alertas_vs_capacidad", "deforestacion_deter")
chequeo("Ayuda muestra los límites del semáforo desde las fichas",
        not at.error and all(t in texto for i in decisores for t in fichas[i]["umbral"].values()))

# umbrales que ninguna página puede tener escritos a mano
FUENTES = [p for p in (RAIZ / "frontend").rglob("*.py") if p.name != "servicio_stub.py"]
fijos = [f"{u['mae_max']:.3f}", f"{u['recall_min']:.3f}", f"{u['fa_max']:.4f}", f"{p75:,.0f}", f"{p90:,.0f}", f"{p75:.0f}", f"{p90:.0f}"]
a_mano = [(p.name, n) for p in FUENTES for n in fijos if n in p.read_text(encoding="utf-8")]
a_mano += [(p.name, m.group(0)) for p in FUENTES
           for m in re.finditer(rf"capacidad[^\n]{{0,40}}\b({cap['base']}|{cap['sensibilidad'][1]})\b", p.read_text(encoding="utf-8"))]
chequeo("ninguna página escribe umbrales a mano", not a_mano, f"({a_mano[:4]})" if a_mano else "")

print("== 7. Sin umbrales antiguos ==")
# se arman por partes para que este archivo no los contenga
ANTIGUOS = re.compile(r"(?<![\d.])(" + "|".join(["5" + r"\.78[67]", "0" + r"\.47[78]", "0" + r"\.042"]) + ")")
revisar = [RAIZ / "ia_models" / "modelos_metadata.json"]
for carpeta in ("frontend", "backend"):
    revisar += [p for p in (RAIZ / carpeta).rglob("*") if p.suffix in (".py", ".json", ".md", ".toml", ".txt", ".css", ".html")]
hallados = [(p.relative_to(RAIZ).as_posix(), m.group(1)) for p in revisar for m in ANTIGUOS.finditer(p.read_text(encoding="utf-8"))]
chequeo(f"cero apariciones de umbrales antiguos en {len(revisar)} archivos", not hallados, f"({hallados[:5]})" if hallados else "")

print("== 8. Sin emojis en frontend/ ==")
EMOJI = re.compile("[\U0001F000-\U0001FAFFℹ‼⁉⃣↔-↪⌀-⏿■-◿"
                   "☀-➿⬀-⯿️]")
archivos = [p for p in (RAIZ / "frontend").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
con_emoji = [(p.relative_to(RAIZ).as_posix(), n, f"U+{ord(m):04X}") for p in archivos
             for n, linea in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) for m in EMOJI.findall(linea)]
chequeo(f"cero emojis en {len(archivos)} archivos de frontend/", not con_emoji, f"({con_emoji[:6]})" if con_emoji else "")

print("\nRESULTADO:", "TODO OK" if not fallas else f"FALLAS: {fallas}")
sys.exit(1 if fallas else 0)
