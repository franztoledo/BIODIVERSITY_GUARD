"""Pruebas del resumen semanal y mensual, de la búsqueda de municipios y de las páginas nuevas.

Uso: python backend/probar_t2.py
Usa una base SQLite temporal (copia de la semilla); no toca la base de trabajo ni la semilla.
"""
import io
import os
import re
import sys
import tempfile
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "frontend")]
os.environ["BG_DB"] = str(Path(tempfile.mkdtemp(prefix="bg_t2_")) / "prueba.db")
os.environ.pop("DATABASE_URL", None)
os.environ.pop("BG_SERVICIO", None)

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
from streamlit.util import calc_hash  # noqa: E402

import perfiles as PF  # noqa: E402
import textos as T  # noqa: E402
import textos_t2 as T2  # noqa: E402
from backend import servicio as S  # noqa: E402
from paginas import buscar_municipio as BM  # noqa: E402
from paginas import resumen as R  # noqa: E402

fallas = []
# mismos rangos que probar_frontend.py, escritos como números
RANGOS = [(0x1F000, 0x1FAFF), (0x2139, 0x2139), (0x203C, 0x203C), (0x2049, 0x2049), (0x20E3, 0x20E3), (0x2194, 0x21AA),
          (0x2300, 0x23FF), (0x25A0, 0x25FF), (0x2600, 0x27BF), (0x2B00, 0x2BFF), (0xFE0F, 0xFE0F)]
EMOJI = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in RANGOS) + "]")


def chequeo(nombre, cond, detalle=""):
    print(("OK    " if cond else "FALLA ") + nombre + (f"  {detalle}" if detalle else ""))
    if not cond:
        fallas.append(nombre)


def semanas(*filas):
    return pd.DataFrame(filas, columns=["semana", "n_alertas", "n_urgentes", "n_atencion", "focos_7d", "deter_ha",
                                        "estado_general"])


print("== 1. Reglas del resumen mensual (casos construidos) ==")
caso = semanas(("2026-01-05", 10, 2, 8, 100, 5.0, "verde"), ("2026-01-12", 20, 4, 16, 200, None, "rojo"),
               ("2026-01-19", 30, 0, 30, 300, 7.0, "ambar"), ("2026-02-02", 40, 10, 30, 50, 1.0, "verde"),
               ("2026-02-09", 40, 10, 30, 50, 1.0, "ambar"), ("2026-02-16", 40, 10, 30, 50, 1.0, "verde"),
               ("2026-03-02", 5, 1, 4, 10, None, "sin_dato"))
m = R.por_mes(caso).set_index("mes")
ene, feb, mar = m.loc["2026-01"], m.loc["2026-02"], m.loc["2026-03"]
chequeo("alertas: promedio y pico", ene.n_alertas == 20 and ene.n_alertas_pico == 30)
chequeo("urgentes: promedio y pico", ene.n_urgentes == 2 and ene.n_urgentes_pico == 4)
chequeo("focos y deforestación: suma", ene.focos_7d == 600 and ene.deter_ha == 12)
chequeo("mes sin dato de deforestación", pd.isna(mar.deter_ha))
chequeo("semáforo: el peor de las semanas", ene.estado_general == "rojo" and feb.estado_general == "ambar"
        and mar.estado_general == "sin_dato")
chequeo("mes incompleto con menos de 3 semanas", not ene.incompleto and not feb.incompleto and bool(mar.incompleto))
chequeo("cambio entre meses completos", feb.cambio_alertas == 20 and feb.cambio_focos == -450)
chequeo("sin cambio si un mes está incompleto", pd.isna(mar.cambio_focos) and pd.isna(ene.cambio_focos))
t, estados = R.cuadro(caso, T2.RS["mes"])
chequeo("el cuadro va del mes más reciente al más antiguo y marca el incompleto",
        t.iloc[0][T2.RS["periodo"]].startswith("Marzo 2026") and T2.RS["incompleto"] in t.iloc[0][T2.RS["periodo"]]
        and t.iloc[0][T2.RS["cambio_focos"]] == T2.RS["no_comparable"] and t.iloc[-1][T2.RS["cambio_focos"]] == T2.RS["sin_anterior"]
        and estados == ["sin_dato", "ambar", "rojo"])
t, _ = R.cuadro(caso, T2.RS["semana"])
chequeo("cuadro semanal: una fila por semana y cambio frente a la anterior",
        len(t) == 7 and t.iloc[0][T2.RS["cambio_alertas"]] == "-35" and t.iloc[-1][T2.RS["cambio_alertas"]] == T2.RS["sin_anterior"])

print("== 2. Tendencia de 4 semanas ==")
for nombre, valores, esperado in [("sube", [10, 10, 12, 12], "sube"), ("baja", [10, 10, 8, 8], "baja"),
                                  ("estable en el margen", [10, 10, 11, 11], "estable"), ("igual", [5, 5, 5, 5], "estable"),
                                  ("desde cero", [0, 0, 1, 1], "sube"), ("todo cero", [0, 0, 0, 0], "estable"),
                                  ("solo usa las últimas 4", [900, 1, 1, 1, 1], "estable")]:
    chequeo(f"tendencia: {nombre}", R.tendencia(valores)[0] == esperado)
chequeo("con menos de 4 semanas no hay tendencia", R.tendencia([1, 2, 3]) is None
        and R.frase_tendencia(caso.head(3)) == T2.RS["tendencia_sin_datos"].format(n=4))
chequeo("la regla está escrita en el cartel", all(str(n) in T.QUE_VEO["resumen"][0] for n in (4, 10))
        and str(T2.SEMANAS_MINIMAS_MES) in T.QUE_VEO["resumen_mes"][0])

print("== 3. Resumen real: mismas cifras que resumen_ejecutivo ==")
S._asegurar_base()
t0 = time.time()
rapido = S.resumen_semanas()
t_rapido = time.time() - t0
t0 = time.time()
lento = {s: S.resumen_ejecutivo(s) for s in S.semanas_disponibles()}
t_lento = time.time() - t0
print(f"      {len(rapido)} semanas: resumen_semanas {t_rapido:.2f} s; resumen_ejecutivo semana por semana {t_lento:.2f} s")
chequeo("todas las semanas", list(rapido.semana) == list(lento))
distintas = [r.semana for r in rapido.itertuples()
             if (r.n_alertas, r.n_urgentes, r.n_atencion, r.focos_7d, r.estado_general)
             != tuple(lento[r.semana][k] for k in ("n_alertas", "n_urgentes", "n_atencion", "focos_7d_total", "estado_general"))
             or r.deter_ha != lento[r.semana]["deforestacion"]["valor"]]
chequeo("alertas, urgentes, atención, focos, semáforo y deforestación iguales", not distintas, str(distintas[:3]))
chequeo("tarda menos de 3 segundos", t_rapido < 3, f"{t_rapido:.2f} s")

print("== 4. Búsqueda e historial de municipio ==")
semana = S.ultima_semana()
t_al = S.tabla_alertas(semana)
chequeo("hay 543 municipios", len(t_al) == 543)
muestra = pd.concat([t_al.head(2), t_al[t_al.es_alerta].tail(1), t_al.tail(2)])
for r in muestra.itertuples():
    h = S.historial_municipio(r.municipio_norm, r.uf)
    u = h.set_index("semana").loc[semana]
    nivel = S.top_prioridades(semana, len(t_al))
    nivel = nivel[(nivel.municipio.str.casefold() == r.municipio_norm.casefold()) & (nivel.uf == r.uf)].nivel.iloc[0]
    chequeo(f"historial de {r.municipio_norm} ({r.uf})", len(h) == len(lento) and u.focos_7d == r.focos_7d
            and bool(u.es_alerta) == bool(r.es_alerta) and u.nivel == nivel and u.clase_riesgo == r.clase_riesgo)
chequeo("municipio inexistente: historial vacío", S.historial_municipio("NO EXISTE", "PA").empty)
muni = pd.DataFrame([dict(municipio="Zeta", uf="PA", municipio_norm="ZETA"), dict(municipio="Alfa", uf="MT", municipio_norm="ALFA")])
chequeo("opciones ordenadas con nombre y estado", list(BM.opciones(muni)) == ["Alfa (MT)", "Zeta (PA)"])
chequeo("una columna que falta se muestra como «Sin dato»", BM.dato({}, "focos_30d", 1) == "Sin dato"
        and BM.dato({"focos_30d": float("nan")}, "focos_30d", 1) == "Sin dato" and BM.dato({"nivel": ""}, "nivel") == "Sin dato")
chequeo("el nombre del archivo no lleva tildes", BM.sin_tildes("São João") == "sao joao")

print("== 5. Perfiles ==")
chequeo("Operativo: incidentes después de «Qué hacer»",
        PF.PERFILES["Operativo"]["paginas"] == ["inicio", "mapa_alertas", "que_hacer", "incidentes", "datos", "ayuda"])
chequeo("Gestión: resumen y búsqueda después de Inicio",
        PF.PERFILES["Gestión"]["paginas"] == ["inicio", "resumen", "buscar_municipio", "indicadores", "que_hacer", "ayuda"])
chequeo("Técnico no cambia", PF.PERFILES["Técnico"]["paginas"]
        == ["confianza", "modelo_aceptable", "indicadores", "detalle_tecnico", "datos", "ayuda"])
chequeo("el perfil por defecto sigue siendo Operativo", PF.PERFIL_DEFECTO == "Operativo")

print("== 6. Páginas nuevas ==")
visto_todo = []


def pagina(clave, perfil, semana_):
    at = AppTest.from_file(str(RAIZ / "frontend" / "app.py"), default_timeout=600)
    at.session_state["perfil_sel"] = perfil
    at.run()
    at._page_hash = calc_hash(PF.PAGINAS[clave][3])
    at.run()
    at.selectbox(key="semana_sel").set_value(semana_).run()
    return at


def texto(at):
    return " ".join(str(x.value) for tipo in ("markdown", "header", "subheader", "caption", "info", "success")
                    for x in getattr(at, tipo))


def limpio(at):
    return not at.exception and not at.error


def revisar(nombre, at, cartel, leyendas):
    t = texto(at)
    visto_todo.append(t)
    chequeo(f"{nombre}: sin excepciones", limpio(at), str([str(e.value)[:300] for e in list(at.exception) + list(at.error)]))
    chequeo(f"{nombre}: cartel y leyenda", cartel in re.findall(r"data-queveo='(\w+)'", t)
            and set(leyendas) <= set(re.findall(r"data-leyenda='(\w+)'", t)), str(re.findall(r"data-leyenda='(\w+)'", t)))


def recorrer(semana_):
    at = pagina("resumen", "Gestión", semana_)
    revisar(f"Resumen por semana ({semana_})", at, "resumen", ["resumen"])
    chequeo("dos gráficos y botón de descarga", len(at.get("plotly_chart")) == 2 and len(at.get("download_button")) == 1)
    at.radio(key="rs_modo").set_value(T2.RS["mes"]).run()
    revisar(f"Resumen por mes ({semana_})", at, "resumen_mes", ["resumen"])
    at = pagina("buscar_municipio", "Gestión", semana_)
    revisar(f"Buscar municipio sin elegir ({semana_})", at, "buscar_municipio", ["alertas_municipio", "riesgo_f2"])
    caja = at.selectbox(key="bm_municipio")
    chequeo("el cuadro ofrece los 543 municipios", len(caja.options) == 543, str(len(caja.options)))
    primero = S.top_prioridades(semana_, 1).iloc[0]
    caja.set_value(f"{primero.municipio} ({primero.uf})").run()
    revisar(f"Ficha de {primero.municipio} ({semana_})", at, "buscar_municipio", ["alertas_municipio", "riesgo_f2"])
    chequeo("la ficha trae situación, plan e historial", all(x in texto(at) for x in
            (T2.BM["situacion"], T2.BM["accion"], T2.BM["avisar"], T2.BM["historial"], primero.nivel))
            and len(at.get("plotly_chart")) == 1 and len(at.get("download_button")) == 1)
    revisar(f"Reportar un incidente ({semana_})", pagina("incidentes", "Operativo", semana_), "incidentes", ["incidentes"])


recorrer("2026-08-31")
alertas_antes = S.tabla_alertas("2026-08-31")
kpis_antes = S.resumen_kpis("2026-08-31")
print("      cargando la semana 2026-09-07...")
chequeo("se carga la semana siguiente", S.simular_siguiente_semana()["ok"] and S.ultima_semana() == "2026-09-07")
st.cache_data.clear()
recorrer("2026-09-07")

primero = S.top_prioridades("2026-09-07", 1).iloc[0]
norm = S.tabla_alertas("2026-09-07").sort_values("prioridad").iloc[0]
S.registrar_incidente(norm.municipio_norm, norm.uf, "Humo visible", "ejemplo <b>", semana_referencia="2026-09-07")
st.cache_data.clear()
at = pagina("resumen", "Gestión", "2026-09-07")
chequeo("el resumen muestra los incidentes del periodo", limpio(at) and T2.RS["incidentes_titulo"] in texto(at)
        and T2.RS["reportados"] in texto(at))
at = pagina("buscar_municipio", "Gestión", "2026-09-07")
at.selectbox(key="bm_municipio").set_value(f"{primero.municipio} ({primero.uf})").run()
chequeo("la ficha lista sus incidentes y escapa la nota", limpio(at) and T2.BM["incidentes"] in texto(at)
        and "ejemplo &lt;b&gt;" in texto(at))
g = R.incidentes_por_periodo(S.listar_incidentes(limite=None), T2.RS["mes"])
chequeo("incidentes por periodo", g.to_dict("records") == [dict(periodo="2026-09", reportados=1, atendidos=0)])

print("== 7. Descarga CSV ==")
t, _ = R.cuadro(S.resumen_semanas(), T2.RS["semana"])
datos = t.to_csv(index=False).encode("utf-8-sig")
chequeo("CSV con marca utf-8 y las columnas que se ven", datos.startswith(b"\xef\xbb\xbf")
        and list(pd.read_csv(io.BytesIO(datos), encoding="utf-8-sig").columns) == list(t.columns) and len(t) == 37)

print("== 8. KPI, semáforo y umbrales sin cambios ==")
chequeo("las alertas y KPI de 2026-08-31 no cambian al cargar y reportar",
        S.tabla_alertas("2026-08-31").equals(alertas_antes)
        and [k for k in S.resumen_kpis("2026-08-31") if not k["id"].startswith("control_")]
        == [k for k in kpis_antes if not k["id"].startswith("control_")])
chequeo("diez KPI", len(kpis_antes) == 10, str(len(kpis_antes)))
ANTIGUOS = ["5" + ".787", "0" + ".478", "0" + ".042"]  # por partes: probar_umbrales no admite que estén escritos
viejos = [v for v in ANTIGUOS if any(v in x for x in visto_todo)]
codigo = [RAIZ / "frontend" / p for p in ("textos_t2.py", "paginas/resumen.py", "paginas/buscar_municipio.py",
                                           "paginas/incidentes.py", "textos_modelo.py", "paginas/modelo_aceptable.py")]
codigo = [p for p in codigo if p.exists()]  # los de la página del modelo van en otro commit y pueden revertirse
viejos += [f"{p.name}:{v}" for p in codigo for v in ANTIGUOS if v in p.read_text(encoding="utf-8")]
chequeo("ningún umbral viejo en pantallas ni código nuevo", not viejos, str(viejos))

print("== 9. Sin emojis ==")
archivos = codigo + [RAIZ / "backend" / p for p in ("servicio.py", "base_datos.py", "probar_t2.py", "probar_incidentes.py")]
con = [p.name for p in archivos if EMOJI.search(p.read_text(encoding="utf-8"))]
chequeo("cero emojis", not con and not EMOJI.search(" ".join(visto_todo)), str(con))

print("\nRESULTADO:", "TODO OK" if not fallas else f"FALLAS: {fallas}")
sys.exit(1 if fallas else 0)
