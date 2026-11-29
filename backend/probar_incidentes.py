"""Pruebas de los incidentes con una base SQLite temporal. Nunca toca la semilla, la base de trabajo ni Neon.

Uso: python backend/probar_incidentes.py
"""
import hashlib
import os
import sys
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "frontend")]
TMP = Path(tempfile.mkdtemp(prefix="bg_incidentes_"))
os.environ["BG_DB"] = str(TMP / "prueba.db")
os.environ.pop("DATABASE_URL", None)  # siempre SQLite temporal
os.environ.pop("BG_SERVICIO", None)

from streamlit.testing.v1 import AppTest  # noqa: E402
from streamlit.util import calc_hash  # noqa: E402

import perfiles as PF  # noqa: E402
import textos_t2 as T2  # noqa: E402
from backend import base_datos as B  # noqa: E402
from backend import servicio as S  # noqa: E402

fallas = []


def chequeo(nombre, cond, detalle=""):
    print(("OK    " if cond else "FALLA ") + nombre + (f"  {detalle}" if detalle else ""))
    if not cond:
        fallas.append(nombre)


def huella(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def tablas():
    c = B.conectar(S.ruta_db())
    try:
        return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
    finally:
        c.close()


SEMILLA_ANTES = huella(S.SEMILLA)

print("== 1. La tabla se crea sola ==")
S._asegurar_base()
chequeo("la base copiada de la semilla no trae la tabla", "incidentes" not in tablas())
chequeo("al conectar el servicio queda creada", S.contar_incidentes_abiertos() == 0 and "incidentes" in tablas())
chequeo("crearla otra vez no falla", S.contar_incidentes_abiertos() == 0)
chequeo("no está entre las tablas que copia la migración ni borra borrar_tablas", "incidentes" not in B.TABLAS)
chequeo("info_base no cambia sus tablas", set(S.info_base()["registros"]) == set(B.TABLAS))

semana = S.ultima_semana()
alertas_antes = S.tabla_alertas(semana)
kpis_antes = S.resumen_kpis(semana)
pred_antes = S.predicciones(semana)
resumen_antes = S.resumen_ejecutivo(semana)

print("== 2. Crear, listar, marcar y contar ==")
muni = alertas_antes.iloc[0]
r1 = S.registrar_incidente(muni.municipio_norm, muni.uf, "Humo visible", "  Humo al norte\ndel río  ", semana_referencia=semana)
r2 = S.registrar_incidente(muni.municipio_norm.lower(), muni.uf, "Otro")
chequeo("se crean dos avisos", r1["ok"] and r2["ok"] and r2["id"] > r1["id"], f"{r1['mensaje']} {r1['id']} {r2['id']}")
d = S.listar_incidentes()
chequeo("se listan, el más reciente primero", list(d.columns) == S.COLUMNAS_INCIDENTES and list(d.id) == [r2["id"], r1["id"]])
f = d.set_index("id").loc[r1["id"]]
chequeo("la nota queda recortada y sin saltos de línea", f.nota == "Humo al norte del río", repr(f.nota))
chequeo("municipio normalizado, semana vista y estado", f.municipio_norm == muni.municipio_norm and f.semana_referencia == semana
        and f.estado == "abierto" and f.atendido_en is None)
chequeo("sin semana indicada usa la última", d.set_index("id").loc[r2["id"]].semana_referencia == semana)
chequeo("cuenta 2 abiertos", S.contar_incidentes_abiertos() == 2)
m = S.marcar_atendido(r1["id"])
chequeo("marcar atendido", m["ok"] and S.contar_incidentes_abiertos() == 1)
at_ = S.listar_incidentes("atendido")
chequeo("aparece en atendidos con fecha", list(at_.id) == [r1["id"]] and bool(at_.atendido_en.iloc[0]))
chequeo("marcarlo dos veces avisa y no cambia nada", not S.marcar_atendido(r1["id"])["ok"] and not S.marcar_atendido(10**9)["ok"])
chequeo("filtro por municipio", len(S.listar_incidentes(municipio=muni.municipio_norm, uf=muni.uf)) == 2
        and S.listar_incidentes(municipio=muni.municipio_norm, uf="XX").empty)
chequeo("límite", len(S.listar_incidentes(limite=1)) == 1 and len(S.listar_incidentes(limite=None)) == 2)

print("== 3. Rechazos ==")
total = len(S.listar_incidentes(limite=None))
for nombre, args in [("municipio inexistente", ("CIUDAD INVENTADA", muni.uf, "Otro", "")),
                     ("municipio de otro estado", (muni.municipio_norm, "XX", "Otro", "")),
                     ("tipo inválido", (muni.municipio_norm, muni.uf, "Inventado", "")),
                     ("nota larga", (muni.municipio_norm, muni.uf, "Otro", "a" * (S.MAX_NOTA + 1))),
                     ("intento de inyección en el municipio", ("x'; DROP TABLE incidentes; --", muni.uf, "Otro", ""))]:
    r = S.registrar_incidente(*args)
    chequeo(f"rechaza {nombre}", not r["ok"] and r["id"] is None and len(r["mensaje"]) > 10, r["mensaje"])
chequeo("ningún rechazo guardó nada", len(S.listar_incidentes(limite=None)) == total)
chequeo("la nota con el largo máximo se acepta", S.registrar_incidente(muni.municipio_norm, muni.uf, "Otro", "a" * S.MAX_NOTA)["ok"])

MALA = "<script>alert(1)</script> [enlace](http://ejemplo.invalid)"
r = S.registrar_incidente(muni.municipio_norm, muni.uf, "Otro", MALA)
chequeo("una nota con HTML se guarda como texto", r["ok"] and S.listar_incidentes().set_index("id").loc[r["id"]].nota == MALA)

print("== 4. Se escapa al mostrar ==")


def pagina(clave, perfil="Operativo"):
    at = AppTest.from_file(str(RAIZ / "frontend" / "app.py"), default_timeout=600)
    at.session_state["perfil_sel"] = perfil
    at.run()
    at._page_hash = "" if clave == "inicio" else calc_hash(PF.PAGINAS[clave][3])
    at.run()
    return at


def html(at):
    return " ".join(str(x.value) for x in at.markdown)


at = pagina("incidentes")
chequeo("la página abre sin errores", not at.exception and not at.error, str([str(e.value)[:300] for e in at.exception]))
chequeo("el HTML llega escapado", "&lt;script&gt;" in html(at) and "<script>" not in html(at))
chequeo("aviso de demostración visible", T2.IC["aviso"] in html(at))

print("== 5. Formulario, botón de atender e Inicio ==")
antes = S.contar_incidentes_abiertos()
at.selectbox(key="ic_tipo_0").set_value("Quema no autorizada")
at.text_area(key="ic_nota_0").set_value("prueba desde la pantalla")
next(b for b in at.button if b.label == T2.IC["boton"]).click().run()
chequeo("el botón Avisar guarda y confirma", not at.exception and S.contar_incidentes_abiertos() == antes + 1
        and any(x.value == T2.IC["enviado"] for x in at.success), str([e.value for e in at.error]))
nuevo = S.listar_incidentes().iloc[0]
primero = S.tabla_alertas(semana).sort_values("prioridad").iloc[0]
chequeo("por defecto avisa en el primer municipio en alerta",
        nuevo.municipio_norm == primero.municipio_norm and nuevo.uf == primero.uf, f"{nuevo.municipio} {nuevo.uf}")
chequeo("el nuevo aparece en la lista", "prueba desde la pantalla" in html(at))
at.button(key=f"ic_atender_{nuevo.id}").click().run()
chequeo("«Marcar como atendido» funciona", not at.exception and S.contar_incidentes_abiertos() == antes)

n = S.contar_incidentes_abiertos()
ini = pagina("inicio")
boton = [b for b in ini.button if b.key == "ir_incidentes"]
chequeo("Inicio muestra la línea con la cantidad", len(boton) == 1 and boton[0].label.startswith(str(n)),
        boton[0].label if boton else "")
boton[0].click().run()
chequeo("la línea abre la página de incidentes", not ini.exception and T2.IC["aviso"] in html(ini))
chequeo("el perfil Gestión no ve la línea", not [b for b in pagina("inicio", "Gestión").button if b.key == "ir_incidentes"])
for i in S.listar_incidentes("abierto", limite=None).id:
    S.marcar_atendido(i)
chequeo("sin abiertos no se muestra nada en Inicio", not [b for b in pagina("inicio").button if b.key == "ir_incidentes"])

print("== 6. Tope de abiertos ==")
tope = S.MAX_ABIERTOS
chequeo("el tope es de 500", tope == 500)
S.MAX_ABIERTOS = 3
oks = [S.registrar_incidente(muni.municipio_norm, muni.uf, "Otro")["ok"] for _ in range(3)]
r = S.registrar_incidente(muni.municipio_norm, muni.uf, "Otro")
chequeo("al llegar al tope rechaza con un mensaje claro", all(oks) and not r["ok"] and "máximo" in r["mensaje"]
        and S.contar_incidentes_abiertos() == 3, r["mensaje"])
S.marcar_atendido(S.listar_incidentes("abierto").id.iloc[0])
chequeo("al atender uno vuelve a aceptar", S.registrar_incidente(muni.municipio_norm, muni.uf, "Otro")["ok"])
S.MAX_ABIERTOS = tope

print("== 7. No cambian alertas, KPI ni predicciones ==")
chequeo("alertas iguales", S.tabla_alertas(semana).equals(alertas_antes))
chequeo("KPI iguales", S.resumen_kpis(semana) == kpis_antes)
chequeo("predicciones iguales", S.predicciones(semana).equals(pred_antes))
chequeo("resumen y semáforo iguales", S.resumen_ejecutivo(semana) == resumen_antes)
chequeo("la semilla no se tocó", huella(S.SEMILLA) == SEMILLA_ANTES)

print("== 8. Servicio de ejemplo ==")
import servicio_stub as ST  # noqa: E402

chequeo("el stub devuelve vacío y no guarda", ST.listar_incidentes().empty and ST.contar_incidentes_abiertos() == 0
        and not ST.registrar_incidente("a", "PA", "Otro")["ok"] and not ST.marcar_atendido(1)["ok"])

print("== 9. SQL para PostgreSQL (sin servidor) ==")


class Falsa:
    """Anota las sentencias tal como saldrían hacia PostgreSQL."""

    def __init__(self):
        self.sentencias = []

    def execute(self, sql, params=()):
        self.sentencias.append((sql, tuple(params)))

    def commit(self):
        self.sentencias.append(("COMMIT", ()))

    def rollback(self):
        self.sentencias.append(("ROLLBACK", ()))


falsa = Falsa()
B.crear_tabla_incidentes(B.Conexion(falsa, "postgres", "postgresql://x@127.0.0.1/y"))
for sql, params in falsa.sentencias:
    print("      ", sql, params or "")
sql = [s for s, _ in falsa.sentencias]
chequeo("candado, creación idempotente y confirmación", sql[0] == "SELECT pg_advisory_xact_lock(%s)"
        and sql[1].startswith("CREATE TABLE IF NOT EXISTS incidentes (id BIGSERIAL PRIMARY KEY") and sql[2:] == ["COMMIT"])
chequeo("no borra ni altera nada", not any(p in " ".join(sql).upper() for p in ("DROP", "ALTER", "DELETE", "TRUNCATE")))

print("\nRESULTADO:", "TODO OK" if not fallas else f"FALLAS: {fallas}")
sys.exit(1 if fallas else 0)
