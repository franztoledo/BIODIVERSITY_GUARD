"""Pruebas de la comparación de modelos y de las matrices de confusión.

Uso: python backend/probar_modelo.py
Usa una base temporal para abrir la página; no toca la base de trabajo ni escribe en resultados/.
"""
import os
import re
import sys
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "frontend")]
os.environ["BG_DB"] = str(Path(tempfile.mkdtemp(prefix="bg_modelo_")) / "prueba.db")
os.environ.pop("DATABASE_URL", None)
os.environ.pop("BG_SERVICIO", None)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import f1_score, recall_score  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
from streamlit.util import calc_hash  # noqa: E402

import perfiles as PF  # noqa: E402
import textos as T  # noqa: E402
import textos_modelo as TM  # noqa: E402
from backend import comparacion_modelos as C  # noqa: E402

fallas = []
# mismos rangos que probar_frontend.py, escritos como números
RANGOS = [(0x1F000, 0x1FAFF), (0x2139, 0x2139), (0x203C, 0x203C), (0x2049, 0x2049), (0x20E3, 0x20E3), (0x2194, 0x21AA),
          (0x2300, 0x23FF), (0x25A0, 0x25FF), (0x2600, 0x27BF), (0x2B00, 0x2BFF), (0xFE0F, 0xFE0F)]
EMOJI = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in RANGOS) + "]")


def chequeo(nombre, cond, detalle=""):
    print(("OK    " if cond else "FALLA ") + nombre + (f"  {detalle}" if detalle else ""))
    if not cond:
        fallas.append(nombre)


meta = C.leer_meta()
metricas = C.cargar_metricas()
comp = {f: C.comparar(metricas, meta, f) for f in C.FRENTES}
frases = {f: C.frases(comp[f], TM.MC) for f in C.FRENTES}

print("== (a) Regla de empate ==")
chequeo("primero", C.veredicto(1, 0.5, 0.1) == "primero")
chequeo("empatado: diferencia menor que la variación", C.veredicto(2, 0.05, 0.1) == "empatado")
chequeo("peor: diferencia mayor que la variación", C.veredicto(2, 0.2, 0.1) == "peor")
chequeo("peor: diferencia igual a la variación (no es menor)", C.veredicto(3, 0.1, 0.1) == "peor")


def inventado(valores_cv, desv):
    """Métricas construidas a mano para F1 a 7 días: el elegido es LightGBM sin SISAM."""
    filas = []
    for (modelo, variante, sisam), cv in valores_cv.items():
        for evaluacion, valor in (("cv_promedio", cv), ("cv_desviacion", desv), ("prueba_2025", cv)):
            filas.append(dict(frente="f1_7d", modelo=modelo, variante=variante, tratamiento="no aplica", sisam=sisam,
                              evaluacion=evaluacion, subconjunto="todas", metrica="MAE", valor=valor))
    return pd.DataFrame(filas)


for caso, otro, desv, esperado in [("primero", 4.0, 0.1, "primero"), ("empatado", 2.95, 0.1, "empatado"),
                                   ("peor", 2.0, 0.1, "peor")]:
    c = C.comparar(inventado({("lgbm", "ajustado", "sin"): 3.0, ("xgb", "ajustado", "con"): otro,
                              ("persistencia", "baseline", "no aplica"): 5.0}, desv), meta, "f1_7d")
    t = C.frases(c, TM.MC)["validacion"]
    chequeo(f"caso construido «{caso}»", c["veredicto"] == esperado, c["veredicto"])
    chequeo(f"caso «{caso}»: solo dice «es el mejor» si es el primero", ("es el mejor" in t) == (esperado == "primero"), t[:90])

print("== (b) Porcentajes y rangos ==")
chequeo("mejora con error: de 4 a 3 es 25 %", abs(C.mejora_pct(3, 4, True) - 25) < 1e-9)
chequeo("mejora con nota: de 0.5 a 0.6 es 20 %", abs(C.mejora_pct(0.6, 0.5, False) - 20) < 1e-9)
chequeo("un resultado peor da mejora negativa", C.mejora_pct(5, 4, True) < 0 and C.mejora_pct(0.4, 0.5, False) < 0)
chequeo("posición: menor es mejor", C.posicion([1, 2, 3], 2, True) == 2 and C.posicion([1, 2, 3], 2, False) == 2)
for f in C.FRENTES:
    c, e = comp[f], comp[f]["elegido"]
    publicado = meta["modelos"][f]["metricas"]
    nombre = "F1_macro" if f == "f2" else "MAE"
    chequeo(f"{f}: validación y 2025 del elegido = metadata",
            abs(e["cv"] - publicado["validacion"][nombre]["media"]) < 1e-4
            and abs(e["p2025"] - publicado["prueba_2025"][nombre]) < 1e-4, f"{e['cv']:.4f} {e['p2025']:.4f}")
    chequeo(f"{f}: puestos dentro de rango", 1 <= c["puesto"] <= c["n"] and 1 <= c["puesto_2025"] <= c["n_2025"])
    b = c["barras"]
    chequeo(f"{f}: barras de mejor a peor y un solo elegido",
            list(b.cv) == sorted(b.cv, reverse=not c["menor_mejor"]) and int(b.elegido.sum()) == 1)
    chequeo(f"{f}: cada barra es el mejor resultado de su modelo (salvo la del elegido)",
            all(r.cv == (min if c["menor_mejor"] else max)(c["todas"][c["todas"].modelo == r.modelo].cv)
                for r in b.itertuples() if not r.elegido))

print("== (g) Los números del texto salen de la tabla ==")
for f in C.FRENTES:
    c, e = comp[f], comp[f]["elegido"]
    permitidos = set()
    for _, r in c["todas"].iterrows():
        permitidos |= {C.numero(r.cv, f), C.numero(r.p2025, f), C.numero(r.desv, f)}
    permitidos |= {C.numero(c["diferencia"], f), C.numero(c["diferencia_2025"], f)}
    permitidos |= {str(c[k]) for k in ("puesto", "n", "puesto_2025", "n_2025")}
    for r in c["referencias"].values():
        permitidos |= {f"{abs(r[k]):.1f}" for k in ("mejora_cv", "mejora_2025") if r[k] is not None}
    todo = " ".join([frases[f]["validacion"], frases[f]["prueba"], *frases[f]["referencias"]])
    todo = todo.replace("F1", "").replace("2025", "")  # nombre de la medida y año de la prueba
    sueltos = [n for n in re.findall(r"\d+(?:\.\d+)?", todo) if n not in permitidos]
    chequeo(f"{f}: sin cifras ajenas a la tabla", not sueltos, str(sueltos))
    print("      validación:", frases[f]["validacion"])
    print("      2025:", frases[f]["prueba"])
cifras_en_textos = [s for d in (TM.MC, TM.MX) for s in re.findall(r"\d+[.,]\d+", str(d))]
chequeo("textos_modelo.py no trae cifras decimales escritas", not cifras_en_textos, str(cifras_en_textos))

print("== (c) Matriz de riesgo ==")
datos = C.leer_matrices()
chequeo("existe resultados/matrices_confusion_2025.json", datos is not None)
directo = C.calcular_matrices()
chequeo("el JSON coincide con el cálculo directo", datos == directo)
m2 = datos["f2"]
medidas = C.metricas_matriz(m2["matriz"])
publicado = meta["modelos"]["f2"]["metricas"]["prueba_2025"]
chequeo("la matriz suma las filas de 2025 usadas", medidas["total"] == m2["filas_usadas"], f"{medidas['total']}")
pred = pd.read_csv(C.RUTA_PREDICCIONES)
f2 = pred[(pred.frente == "f2") & (pred.modelo == m2["modelo"])]
chequeo("las filas totales de 2025 coinciden", len(f2) == m2["filas_2025"] >= m2["filas_usadas"], f"{len(f2)}")
chequeo("F1 macro = metadata", abs(medidas["f1_macro"] - publicado["F1_macro"]) <= C.TOLERANCIA, f"{medidas['f1_macro']:.4f}")
chequeo("recall de Crítico = metadata", abs(medidas["recall"][3] - publicado["recall_critico"]) <= C.TOLERANCIA,
        f"{medidas['recall'][3]:.4f}")
real = np.repeat(np.repeat(np.arange(4), 4), np.ravel(m2["matriz"]))
dicho = np.repeat(np.tile(np.arange(4), 4), np.ravel(m2["matriz"]))
chequeo("F1 y recall igual que scikit-learn",
        abs(f1_score(real, dicho, average="macro") - medidas["f1_macro"]) < 1e-9
        and abs(recall_score(real, dicho, average=None)[3] - medidas["recall"][3]) < 1e-9)
chequeo("cada fila de porcentajes suma 100", all(abs(sum(f) - 100) < 1e-6 for f in C.porcentajes_fila(m2["matriz"])))
chequeo("confusiones: las dos mayores fuera de la diagonal",
        C.confusiones([[5, 3, 0], [1, 5, 9], [0, 2, 5]]) == [(1, 2, 9), (0, 1, 3)])
chequeo("error de una sola clase", abs(C.errores_de_una_clase([[5, 3, 1], [0, 5, 0], [0, 0, 5]]) - 75) < 1e-9)

print("== (d) Matriz de alerta ==")
(vn, fp), (fn, vp) = datos["alerta"]["matriz"]
a = meta["alerta"]["metricas_2025"]["calibrado"]
chequeo("recall = publicado", abs(vp / (vp + fn) - a["recall"]) < 1e-9, f"{vp / (vp + fn):.4f}")
chequeo("falsas alarmas = publicado", abs(fp / (fp + vn) - a["falsas_alarmas"]) < 1e-9, f"{fp / (fp + vn):.5f}")
chequeo("falsas alarmas por semana = publicado", abs(fp / datos["alerta"]["semanas"] - a["falsas_alarmas_por_semana"]) < 1e-9)
chequeo("la matriz suma las filas de 2025", vn + fp + fn + vp == datos["alerta"]["filas_2025"])
roto = {**datos, "alerta": {**datos["alerta"], "matriz": [[vn, fp], [fn + 50, vp - 50]]},
        "f2": {**m2, "matriz": [[0, *m2["matriz"][0][1:]], *m2["matriz"][1:]]}}
chequeo("una matriz que no reproduce las métricas queda desactivada", C.verificar(roto, meta) == {"alerta": False, "f2": False})

print("== (e) La página en el perfil Técnico ==")


def pagina():
    at = AppTest.from_file(str(RAIZ / "frontend" / "app.py"), default_timeout=600)
    at.session_state["perfil_sel"] = "Técnico"
    at.run()
    at._page_hash = calc_hash(PF.PAGINAS["modelo_aceptable"][3])
    at.run()
    return at


at = pagina()
visto = " ".join(str(x.value) for tipo in ("markdown", "header", "subheader", "caption") for x in getattr(at, tipo))
chequeo("sin excepciones ni errores", not at.exception and not at.error,
        str([str(e.value)[:300] for e in list(at.exception) + list(at.error)]))
chequeo("sin avisos de matriz no publicada", not [i for i in at.info if i.value == TM.MX["no_publicada"]])
chequeo("tres gráficos de comparación y dos matrices", len(at.get("plotly_chart")) == 5, str(len(at.get("plotly_chart"))))
chequeo("carteles", {"modelo_aceptable", "comparacion_modelos", "matriz_confusion"} <= set(re.findall(r"data-queveo='(\w+)'", visto)))
chequeo("leyendas", {"comparacion_modelos", "matriz_confusion"} <= set(re.findall(r"data-leyenda='(\w+)'", visto)))
marcas = [T.MA["razones_titulo"], TM.MC["titulo"], TM.MX["titulo"], T.MA["alerta_titulo"], T.MA["control_titulo"],
          T.MA["limites_titulo"], T.MA["etica_titulo"]]
lugares = [visto.find(x) for x in marcas]
chequeo("se conserva el contenido anterior y el orden pedido", min(lugares) >= 0 and lugares == sorted(lugares), str(lugares))
for f in C.FRENTES:
    chequeo(f"{f}: la frase generada está en pantalla", frases[f]["validacion"] in visto and frases[f]["prueba"] in visto)

print("== (f) Sin emojis ==")
nuevos = [RAIZ / "frontend" / "textos_modelo.py", RAIZ / "frontend" / "paginas" / "modelo_aceptable.py",
          RAIZ / "backend" / "comparacion_modelos.py", RAIZ / "backend" / "generar_matrices.py", Path(__file__)]
con = [p.name for p in nuevos if EMOJI.search(p.read_text(encoding="utf-8"))]
chequeo("cero emojis", not con and not EMOJI.search(visto), str(con))

print("\nRESULTADO:", "TODO OK" if not fallas else f"FALLAS: {fallas}")
sys.exit(1 if fallas else 0)
