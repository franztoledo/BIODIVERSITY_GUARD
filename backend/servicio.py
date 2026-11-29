"""Servicio real de BIODIVERSITY-GUARD-Predict: mismo contrato que frontend/servicio_stub.py, leyendo de la base y de kpis.py.

Base de datos: PostgreSQL si existe DATABASE_URL (si esta vacia se carga la semilla); si no, SQLite en la ruta en la variable de entorno BG_DB (por defecto backend/biodiversity_guard.db). Si no existe se crea al primer uso
(crear_base + precarga de las semanas de 2026 hasta PRECARGA_HASTA, unos 30 a 90 s). Las semanas siguientes de datos/modulo_ia_simulado/
quedan para "Simular siguiente semana" y para subir por la pagina de Ingesta.

Los umbrales y reglas de KPI se toman siempre de backend/kpis.py y de los JSON; aqui no se copian constantes.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from backend import kpis as K  # noqa: E402
from backend.base_datos import (COLUMNAS_PANEL, DIR_SIMULADO, ENTERO, NO_NEGATIVAS, NO_NULAS, RANGOS, RUTA_DB, TABLAS, TEXTO,  # noqa: E402
                                conectar, ingestar_semana, mas7_sql, predecir_semana, url_postgres, validar_archivo)
from backend.base_datos import CANDADO_INCIDENTES, crear_tabla_incidentes  # noqa: E402
from ia_models.pipeline import cargar_metadata  # noqa: E402

PRECARGA_HASTA = "2026-08-31"  # ultima semana de 2026 ya ingestada en la base de demostracion; las siguientes se simulan o se suben
SEMANA_FIN_HISTORIAL = "2025-12-29"
CLASES = ["Bajo", "Moderado", "Alto", "Crítico"]
SEMILLA = RAIZ / "backend" / "semilla" / "biodiversity_guard_semilla.db"  # base ya creada hasta PRECARGA_HASTA (se versiona en git)
_BLOQUEO = threading.RLock()
_RUTA_ALTERNA: list = []  # si no se puede escribir en BG_DB, se usa un directorio temporal
_CACHE: dict = {}
ESTADO_BASE = {"mensaje": "sin iniciar"}


def ruta_db() -> Path:
    if _RUTA_ALTERNA:
        return _RUTA_ALTERNA[0]
    return Path(os.environ.get("BG_DB") or RUTA_DB)


def _progreso(msg: str):
    ESTADO_BASE["mensaje"] = msg
    print(f"[servicio] {msg}", file=sys.stderr, flush=True)


# ------------------------------------------------------------------ base
def _ultima_semana_de(ruta) -> str | None:
    try:
        c = conectar(ruta)
        try:
            return c.execute("SELECT MAX(semana_base) FROM predicciones").fetchone()[0]
        finally:
            c.close()
    except Exception:  # noqa: BLE001
        return None


def crear_base_demo(destino=None, hasta: str = PRECARGA_HASTA, progreso=_progreso) -> Path:
    """Crea la base de demostracion: historial hasta 2025-12-29 y semanas de 2026 ingestadas y predichas hasta `hasta`.

    Lanza RuntimeError si no hay semana_*.csv o si las semanas disponibles no llegan a `hasta`.
    """
    from backend.crear_base import crear_base  # import tardio: solo hace falta al crear

    destino = Path(destino or ruta_db())
    todos = sorted(Path(DIR_SIMULADO).glob("semana_*.csv"))
    if not todos:
        raise RuntimeError(f"No hay archivos semana_*.csv en {DIR_SIMULADO}; no se puede precargar la base de demostración.")
    archivos = [a for a in todos if a.stem.replace("semana_", "") <= hasta]
    ultima_disp = archivos[-1].stem.replace("semana_", "") if archivos else None
    if ultima_disp != hasta:
        raise RuntimeError(f"Las semanas simuladas disponibles llegan hasta {ultima_disp or 'ninguna'} y no alcanzan {hasta} "
                           f"(falta semana_{hasta}.csv en {DIR_SIMULADO}).")
    tmp = destino.with_name(destino.name + ".creando")
    t0 = time.time()
    progreso(f"Creando la base {destino.name} (unos 30 a 90 s la primera vez)...")
    try:
        with tempfile.TemporaryDirectory(prefix="bg_sim_") as carpeta:
            conn = crear_base(tmp, carpeta_simulada=carpeta)  # la simulacion se escribe en una carpeta temporal, no en el repositorio
            for i, a in enumerate(archivos, 1):
                ok, msg, _ = ingestar_semana(conn, a)
                if not ok:
                    raise RuntimeError(f"precarga: {a.name} rechazada: {msg}")
                predecir_semana(conn, a.stem.replace("semana_", ""))
                conn.execute("UPDATE ingestas SET mensaje = ? WHERE id = (SELECT MAX(id) FROM ingestas)", (f"precarga: {a.name}",))
                conn.commit()
                if i % 5 == 0 or i == len(archivos):
                    progreso(f"Precarga de 2026: {i} de {len(archivos)} semanas...")
            real = conn.execute("SELECT MAX(semana_base) FROM predicciones").fetchone()[0]
            conn.close()
        if real != hasta:
            raise RuntimeError(f"La precarga terminó en {real} y no en {hasta}.")
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    destino.parent.mkdir(parents=True, exist_ok=True)
    os.replace(tmp, destino)
    progreso(f"Base lista en {time.time() - t0:,.0f} s (precargada hasta {real}).")
    return destino


def crear_semilla() -> Path:
    """Regenera backend/semilla/biodiversity_guard_semilla.db (base ya creada hasta PRECARGA_HASTA)."""
    return crear_base_demo(SEMILLA)


def _copiar_semilla(destino: Path) -> bool:
    """Copia la semilla a `destino` si existe y llega a PRECARGA_HASTA. True si la copio."""
    if not SEMILLA.exists() or _ultima_semana_de(SEMILLA) != PRECARGA_HASTA:
        return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".copiando")
    shutil.copyfile(SEMILLA, tmp)
    os.replace(tmp, destino)
    return True


_PG_LISTA: set = set()  # URL de PostgreSQL ya comprobadas en este proceso


def _asegurar_postgres(url: str):
    """Comprueba que la base PostgreSQL tenga datos; si esta vacia la carga desde la semilla (idempotente). Nunca borra nada."""
    if url in _PG_LISTA:
        return
    with _BLOQUEO:
        if url in _PG_LISTA:
            return
        c = conectar(url)
        try:
            hay = c.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'predicciones'").fetchone()[0]
            filas = c.execute("SELECT COUNT(*) FROM predicciones").fetchone()[0] if hay else 0
        finally:
            c.close()
        if not filas:
            from backend.migrar_a_postgres import migrar  # import tardio: solo hace falta con la base vacia

            _progreso("Base PostgreSQL vacía: cargando la semilla...")
            migrar(url, SEMILLA, imprimir=_progreso)
        _PG_LISTA.add(url)


def _asegurar_base():
    url = url_postgres()
    if url:
        _asegurar_postgres(url)
        return
    r = ruta_db()
    if r.exists():
        return
    with _BLOQUEO:
        if r.exists():
            return
        for destino in (r, Path(tempfile.gettempdir()) / "biodiversity_guard" / "biodiversity_guard.db"):
            try:
                if _copiar_semilla(destino):
                    if destino != r:
                        _RUTA_ALTERNA[:] = [destino]
                    _progreso(f"Base copiada de la semilla (hasta {PRECARGA_HASTA}) en {destino}.")
                    return
                break  # no hay semilla valida: se crea
            except OSError as e:  # sin permiso de escritura en BG_DB: probar el directorio temporal
                _progreso(f"No se pudo copiar la semilla a {destino}: {e}")
        try:
            crear_base_demo(r)
        except OSError:
            alt = Path(tempfile.gettempdir()) / "biodiversity_guard" / "biodiversity_guard.db"
            _RUTA_ALTERNA[:] = [alt]
            crear_base_demo(alt)


_PG_INCIDENTES: set = set()  # URL de PostgreSQL donde la tabla de incidentes ya se comprobó en este proceso


def _asegurar_incidentes(conn):
    """Crea la tabla de incidentes al conectar, sin migración manual. Un fallo aquí no detiene el resto del dashboard."""
    if conn.motor == "postgres" and conn.url in _PG_INCIDENTES:
        return
    try:
        crear_tabla_incidentes(conn)
        if conn.motor == "postgres":
            _PG_INCIDENTES.add(conn.url)
    except Exception as e:  # noqa: BLE001
        conn.rollback()
        _progreso(f"No se pudo crear la tabla de incidentes: {type(e).__name__}")


def _conn():
    _asegurar_base()
    c = conectar(url_postgres() or ruta_db())
    _asegurar_incidentes(c)
    return c


def _q(sql, params=(), parse_dates=None) -> pd.DataFrame:
    c = _conn()
    try:
        return c.leer(sql, params, parse_dates=parse_dates)
    finally:
        c.close()


def _mas7(semana: str) -> str:
    return (date.fromisoformat(semana) + timedelta(days=7)).isoformat()


def _sem(semana) -> str:
    return str(pd.Timestamp(semana).date()) if semana else ultima_semana()


# ---------------------------------------------------------------- semanas
def semanas_disponibles() -> list[str]:
    return _q("SELECT DISTINCT semana_base FROM predicciones ORDER BY semana_base")["semana_base"].tolist()


def ultima_semana() -> str:
    return semanas_disponibles()[-1]


def _version_cache() -> str:
    """Cambia cuando se ingesta una semana (sirve de llave de cache interna)."""
    return ultima_semana()


# ------------------------------------------------------------ predicciones
def _obs_semana(semana: str) -> pd.DataFrame:
    return _q("SELECT * FROM observaciones_semanales WHERE semana = ? ORDER BY municipio_norm, uf", (semana,))


def _pred_semana(semana: str) -> pd.DataFrame:
    return _q("SELECT * FROM predicciones WHERE semana_base = ? ORDER BY municipio_norm, uf", (semana,))


def predicciones(semana, uf=None) -> pd.DataFrame:
    s = _sem(semana)
    d = _q("""SELECT p.municipio_norm, p.uf, m.lat, m.lon, p.focos_7d, p.focos_30d, p.clase_riesgo, p.prob_bajo, p.prob_moderado,
                     p.prob_alto, p.prob_critico, p.es_alerta, o.num_incendios AS focos_real_7d
              FROM predicciones p
              LEFT JOIN municipios m ON m.municipio_norm = p.municipio_norm AND m.uf = p.uf
              LEFT JOIN observaciones_semanales o ON o.semana = ? AND o.municipio_norm = p.municipio_norm AND o.uf = p.uf
              WHERE p.semana_base = ?
              ORDER BY p.municipio_norm, p.uf""", (_mas7(s), s))
    if uf:
        d = d[d.uf == uf]
    d["es_alerta"] = d["es_alerta"].astype(bool)
    d["clase_riesgo"] = d["clase_riesgo"].fillna("Sin dato")
    return d.reset_index(drop=True)


def tabla_alertas(semana) -> pd.DataFrame:
    s = _sem(semana)
    t = K.tabla_alertas(_pred_semana(s), _obs_semana(s))
    t["es_alerta"] = t["es_alerta"].astype(bool)
    return t


def _real_vs_pred_todo() -> pd.DataFrame:
    """semana_base, municipio, uf, predicho (focos 7 d) y real (focos observados en la semana siguiente, nulo si aun no existe)."""
    return _q(f"""SELECT p.semana_base, p.municipio_norm, p.uf, p.focos_7d AS predicho, o.num_incendios AS real
                 FROM predicciones p
                 LEFT JOIN observaciones_semanales o ON o.municipio_norm = p.municipio_norm AND o.uf = p.uf
                      AND o.semana = {mas7_sql('p.semana_base')}
                 ORDER BY p.semana_base, p.municipio_norm, p.uf""")


def serie_real_vs_predicho(uf=None) -> pd.DataFrame:
    d = _real_vs_pred_todo()
    if uf:
        d = d[d.uf == uf]
    g = d.groupby("semana_base").agg(real_7d=("real", "sum"), pred_7d=("predicho", "sum"), n_real=("real", "count")).reset_index()
    g.loc[g.n_real == 0, "real_7d"] = np.nan
    return g.rename(columns={"semana_base": "semana"})[["semana", "real_7d", "pred_7d"]]


# ---------------------------------------------------------------- contexto
def contexto(semana) -> pd.DataFrame:
    s = _sem(semana)
    return _q("""SELECT uf, AVG(riesgo_fuego_promedio) AS riesgo_fuego_promedio, AVG(pm2_5_reanalise) AS pm2_5, SUM(deter_area_ha) AS deter_area_ha
                 FROM observaciones_semanales WHERE semana = ? GROUP BY uf ORDER BY uf""", (s,))


def umbrales_contexto() -> dict:
    ref = json.loads(K.RUTA_KPI.read_text(encoding="utf-8"))["referencias_de_contexto"]
    v = ref["valor"]
    p75, p90 = K.umbrales_deter()
    return {
        "riesgo_fuego": {"cortes": v["riesgo_fuego_inpe"], "clases": ["Mínimo", "Bajo", "Medio", "Alto", "Crítico"], "fuente": "Cortes del INPE; " + ref["fuente"]},
        "pm2_5": {"ambar": v["pm2_5_oms_ug_m3"], "rojo": v["pm2_5_conama_pi1_ug_m3"], "unidad": "µg/m³",
                  "fuente": f"Guía OMS ({v['pm2_5_oms_ug_m3']}) y estándar CONAMA PI-1 ({v['pm2_5_conama_pi1_ug_m3']})"},
        "deter": {"ambar": float(p75), "rojo": float(p90), "unidad": "ha por semana (suma de los estados)",
                  "fuente": "P75 y P90 del área semanal DETER en 2022 a 2024 (solo entrenamiento)"},
    }


# ------------------------------------------------------------- KPI control
def _control_df() -> pd.DataFrame:
    """KPI de control de kpis.py sobre las predicciones con dato real. Cache por ultima semana."""
    clave = (str(ruta_db()), ultima_semana())
    if _CACHE.get("ctrl_clave") != clave:
        d = _real_vs_pred_todo().dropna(subset=["real"])
        _CACHE["ctrl"] = K.kpis_control(d[["semana_base", "real", "predicho"]]) if len(d) else pd.DataFrame(columns=["semana_base", "mae_movil_4s", "recall_alerta", "falsas_alarmas", "estado"])
        _CACHE["ctrl_clave"] = clave
    return _CACHE["ctrl"].copy()


def kpis_control() -> pd.DataFrame:
    k = _control_df()
    k["estado"] = np.where(k["estado"] == "normal", "dentro", "fuera")
    return k


def estado_modelo() -> dict:
    k = _control_df()
    u = K.umbrales_control()
    umb = {"mae_movil_max": u["mae_max"], "recall_alerta_min": u["recall_min"], "falsas_alarmas_max": u["fa_max"]}
    if k.empty:
        return dict(estado="sin_dato", mensaje="Aún no hay 4 semanas con dato real para evaluar el modelo.", semanas_fuera_umbral=0, umbrales=umb)
    e = K.estado_modelo(k)
    n = int((k.tail(4).estado != "normal").sum())
    est = {"normal": "estable", "vigilar": "vigilancia", "reentrenar recomendado": "reentrenar"}[e["estado"]]
    msg = {"estable": "Modelo estable: " + e["mensaje"], "vigilancia": "En vigilancia: " + e["mensaje"],
           "reentrenar": "Reentrenar recomendado: " + e["mensaje"]}[est]
    return dict(estado=est, mensaje=msg, semanas_fuera_umbral=n, umbrales=umb)


# ---------------------------------------------------------------------- KPI
def _kpis_control_tarjetas(semana: str) -> list[dict]:
    k = _control_df()
    k = k[k.semana_base <= semana]
    return K.tarjetas_control(k.iloc[-1] if len(k) else None)


def resumen_kpis(semana) -> list[dict]:
    s = _sem(semana)
    ini = (date.fromisoformat(s) - timedelta(weeks=60)).isoformat()
    hist = _q("""SELECT semana, uf, SUM(num_incendios) AS num_incendios FROM observaciones_semanales
                 WHERE semana BETWEEN ? AND ? GROUP BY semana, uf""", (ini, s))
    res = K.kpis_resultado(_obs_semana(s), _pred_semana(s), hist, s)
    for x in res:  # el dashboard compara los dos umbrales: sin ambar se iguala al rojo (la tarjeta dice "no se usa")
        if x.get("umbral_ambar") is None:
            x["umbral_ambar"] = x["umbral_rojo"]
    return res + _kpis_control_tarjetas(s)


# ------------------------------------------------------------------ fichas
def fichas() -> list:
    return json.loads(K.RUTA_FICHAS.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ ingesta
def _guardar_temp(archivo_bytes, nombre) -> Path:
    carpeta = Path(tempfile.mkdtemp(prefix="bg_ingesta_"))
    ruta = carpeta / (Path(str(nombre)).name or "semana.csv")
    ruta.write_bytes(archivo_bytes)
    return ruta


def _limpiar(ruta: Path):
    try:
        ruta.unlink(missing_ok=True)
        ruta.parent.rmdir()
    except OSError:
        pass


def especificacion_columnas() -> list[dict]:
    """Lo que la revision exige a cada columna del CSV semanal, leido de las constantes del validador."""
    def tipo(c):
        return "fecha" if c == "semana" else "texto" if c in TEXTO else "entero" if c in ENTERO else "decimal"

    return [dict(columna=c, tipo=tipo(c), minimo=RANGOS.get(c, (None, None))[0], maximo=RANGOS.get(c, (None, None))[1],
                 no_negativa=c in NO_NEGATIVAS, sin_vacios=c in NO_NULAS or c == "semana") for c in COLUMNAS_PANEL]


def _csv_de_semana(semana: str, filas: int | None = None) -> bytes:
    d = _obs_semana(semana)[COLUMNAS_PANEL]
    return (d if filas is None else d.head(filas)).to_csv(index=False).encode("utf-8")


def plantilla_csv(filas: int = 3) -> tuple[str, bytes]:
    """(nombre, CSV) con las columnas obligatorias y unas filas de ejemplo de la ultima semana guardada."""
    return "plantilla_semana.csv", _csv_de_semana(ultima_semana(), filas)


def semana_ejemplo() -> tuple[str, bytes]:
    """(nombre, CSV) de una semana completa: el archivo simulado de la semana esperada y, si no existe, la ultima guardada."""
    esperada = _mas7(ultima_semana())
    ruta = Path(DIR_SIMULADO) / f"semana_{esperada}.csv"
    if ruta.exists():
        return ruta.name, ruta.read_bytes()
    return f"semana_{ultima_semana()}_ya_guardada.csv", _csv_de_semana(ultima_semana())


def _sin_filas(ruta: Path) -> bool:
    """True si el archivo trae todas las columnas y ninguna fila de datos."""
    try:
        d = pd.read_csv(ruta, nrows=1)
    except Exception:  # noqa: BLE001  el validador da el mensaje de archivo ilegible
        return False
    return d.empty and set(COLUMNAS_PANEL) <= set(d.columns)


def validar_semana(archivo_bytes, nombre) -> dict:
    """Valida sin guardar nada. Mensajes con prefijo OK:, AVISO: o ERROR:."""
    ruta = _guardar_temp(archivo_bytes, nombre)
    try:
        if _sin_filas(ruta):
            return dict(ok=False, mensajes=["ERROR: El archivo no tiene filas de datos: solo trae los nombres de las columnas. "
                                            "Llene una fila por municipio y vuelva a subirlo."])
        conn = _conn()
        try:
            df, semana, error = validar_archivo(conn, ruta)
            if error:
                return dict(ok=False, mensajes=[f"ERROR: {error[0].upper()}{error[1:]}."])
            ult = ultima_semana()
            m = [f"OK: columnas obligatorias presentes ({len(COLUMNAS_PANEL)} del panel crudo).",
                 f"OK: una sola semana, {semana.date()} (lunes), siguiente a la última cargada ({ult}).",
                 "OK: tipos numéricos, sin nulos obligatorios y valores dentro de rango.",
                 f"OK: {len(df)} municipios, todos conocidos y sin duplicados."]
            if (df["num_incendios"] == 0).all():
                m.append("AVISO: todos los municipios tienen 0 focos; revise si el archivo es correcto.")
            return dict(ok=True, mensajes=m)
        finally:
            conn.close()
    finally:
        _limpiar(ruta)


def _marcar_ultima_ingesta(conn, mensaje: str):
    conn.execute("UPDATE ingestas SET mensaje = ? WHERE id = (SELECT MAX(id) FROM ingestas)", (mensaje,))


def _ingestar(ruta: Path, modo: str) -> dict:
    with _BLOQUEO:
        conn = _conn()
        semana = None
        try:
            try:
                with conn.transaccion():  # semana y proyeccion juntas: o quedan las dos o ninguna
                    df, semana, error = validar_archivo(conn, ruta)
                    ok, msg, _ = ingestar_semana(conn, ruta)  # si falla deja el registro 'rechazada' y no guarda nada
                    _marcar_ultima_ingesta(conn, f"{modo}: {ruta.name if ok else msg}")
                    if not ok:
                        return dict(ok=False, mensaje=f"Semana rechazada: {msg}.", semana=None if semana is None else str(semana.date()), n_alertas=0)
                    R = predecir_semana(conn, semana)
            except Exception as e:  # noqa: BLE001  todo quedo deshecho; se deja constancia del rechazo
                s_ = None if semana is None else str(semana.date())
                with conn.transaccion():
                    conn.execute("INSERT INTO ingestas (semana, filas, estado, mensaje, fecha) VALUES (?, 0, 'rechazada', ?, ?)",
                                 (s_, f"{modo}: error al guardar o predecir: {e}", time.strftime("%Y-%m-%d %H:%M:%S")))
                return dict(ok=False, mensaje=f"No se pudo calcular la proyección: {e}", semana=s_, n_alertas=0)
            n = int(R["es_alerta"].sum())
            return dict(ok=True, mensaje=f"Semana {semana.date()} cargada y proyectada: {n} municipios en alerta.", semana=str(semana.date()), n_alertas=n)
        finally:
            conn.close()


def ingestar_y_predecir(archivo_bytes, nombre) -> dict:
    ruta = _guardar_temp(archivo_bytes, nombre)
    try:
        return _ingestar(ruta, "subida")
    finally:
        _limpiar(ruta)


def simular_siguiente_semana() -> dict:
    s = _mas7(ultima_semana())
    ruta = Path(DIR_SIMULADO) / f"semana_{s}.csv"
    if not ruta.exists():
        return dict(ok=False, mensaje=f"No hay más semanas simuladas: falta {ruta.name} en datos/modulo_ia_simulado.", semana=None, n_alertas=0)
    return _ingestar(ruta, "simulación")


def reemplazar_ultima_semana(archivo_bytes, nombre) -> dict:
    """Corrige la ULTIMA semana cargada: borra sus observaciones, predicciones y el KPI de control asociado y la vuelve a ingestar.

    Todo en una sola transaccion: si algo falla queda como estaba. Devuelve dict(ok, mensaje, semana, n_alertas)."""
    ruta = _guardar_temp(archivo_bytes, nombre)
    try:
        with _BLOQUEO:
            conn = _conn()
            semana = None
            try:
                ultima = conn.execute("SELECT MAX(semana) FROM observaciones_semanales").fetchone()[0]
                if ultima <= SEMANA_FIN_HISTORIAL:
                    return dict(ok=False, mensaje="No hay ninguna semana cargada después del historial inicial; no hay nada que corregir.", semana=None, n_alertas=0)
                df, semana, error = validar_archivo(conn, ruta, semana_esperada=ultima)
                if error:
                    with conn.transaccion():
                        conn.execute("INSERT INTO ingestas (semana, filas, estado, mensaje, fecha) VALUES (?, 0, 'rechazada', ?, ?)",
                                     (None if semana is None else str(semana.date()), f"reemplazo: {ruta.name}: {error}", time.strftime("%Y-%m-%d %H:%M:%S")))
                    return dict(ok=False, mensaje=f"Reemplazo rechazado: {error}.", semana=None if semana is None else str(semana.date()), n_alertas=0)
                anterior = str(date.fromisoformat(ultima) - timedelta(days=7))
                with conn.transaccion():
                    conn.execute("DELETE FROM observaciones_semanales WHERE semana = ?", (ultima,))
                    conn.execute("DELETE FROM predicciones WHERE semana_base = ?", (ultima,))
                    conn.execute("DELETE FROM kpis_control WHERE semana_base IN (?, ?)", (anterior, ultima))
                    # con la semana borrada, la ultima guardada vuelve a ser la anterior y la ingesta normal aplica
                    ok, msg, _ = ingestar_semana(conn, ruta)
                    if not ok:
                        raise RuntimeError(msg)
                    _marcar_ultima_ingesta(conn, f"reemplazo: {ruta.name}")
                    R = predecir_semana(conn, ultima)  # recalcula tambien el KPI de control de la semana anterior
                n = int(R["es_alerta"].sum())
                return dict(ok=True, mensaje=f"Semana {ultima} reemplazada y proyectada de nuevo: {n} municipios en alerta.", semana=ultima, n_alertas=n)
            except Exception as e:  # noqa: BLE001  la transaccion ya se deshizo
                return dict(ok=False, mensaje=f"No se pudo reemplazar la semana; la base quedó como estaba: {e}", semana=None if semana is None else str(semana.date()), n_alertas=0)
            finally:
                _CACHE.clear()  # la ultima semana no cambia de fecha pero si de datos
                conn.close()
    finally:
        _limpiar(ruta)


def predecir(semana) -> dict:
    """Recalcula y guarda la prediccion de una semana ya ingestada (para la API). No ingesta nada."""
    s = _sem(semana)
    with _BLOQUEO:
        conn = _conn()
        try:
            if not conn.execute("SELECT 1 FROM observaciones_semanales WHERE semana = ? LIMIT 1", (s,)).fetchone():
                return dict(ok=False, mensaje=f"La semana {s} no está ingestada; no hay datos para predecir.", semana=s, n_alertas=0)
            R = predecir_semana(conn, s)
            n = int(R["es_alerta"].sum())
            return dict(ok=True, mensaje=f"Semana {s} proyectada: {n} municipios en alerta.", semana=s, n_alertas=n)
        finally:
            conn.close()


def historial_ingestas() -> pd.DataFrame:
    h = _q("""SELECT i.fecha AS momento, i.semana, i.estado, i.mensaje,
                     (SELECT SUM(es_alerta) FROM predicciones p WHERE p.semana_base = i.semana) AS n_alertas
              FROM ingestas i ORDER BY i.id DESC""")
    h["modo"] = np.where(h.estado == "aceptada", h.mensaje, h.estado + ": " + h.mensaje.fillna(""))
    h["n_alertas"] = h["n_alertas"].where(h.estado != "rechazada")
    return h[["momento", "semana", "modo", "n_alertas"]]


# ---------------------------------------------------------------- estado
def metadata_modelos() -> dict:
    """Contenido de ia_models/modelos_metadata.json: metricas guardadas al entrenar (no se recalcula nada)."""
    return cargar_metadata()


def info_modelo() -> dict:
    m = cargar_metadata()
    return {"version": m["version_modelos"], "fecha_entrenamiento": m["fecha_entrenamiento"]}


def info_base() -> dict:
    """Motor, registros por tabla, ultima semana cargada, ultima ingesta y version del modelo."""
    c = _conn()
    try:
        registros = {t: int(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in TABLAS}
        semana = c.execute("SELECT MAX(semana) FROM observaciones_semanales").fetchone()[0]
        ing = c.execute("SELECT fecha, estado, semana FROM ingestas ORDER BY id DESC LIMIT 1").fetchone()
        return {"motor": "PostgreSQL" if c.motor == "postgres" else "SQLite",
                "registros": registros,
                "ultima_semana": semana,
                "ultima_ingesta": None if ing is None else {"fecha": ing[0], "estado": ing[1], "semana": ing[2]},
                "version_modelo": info_modelo()["version"]}
    finally:
        c.close()


def salud() -> dict:
    """Comprobacion de conexion para la API."""
    c = _conn()
    try:
        c.execute("SELECT 1").fetchone()
    finally:
        c.close()
    base = "PostgreSQL" if url_postgres() else str(ruta_db())  # la URL de PostgreSQL nunca se expone
    return {"base": "ok", "ruta_base": base, "ultima_semana": ultima_semana(), "modelo": info_modelo()}


# ---------------------------------------------------------------- resumen de todas las semanas y ficha de un municipio
def resumen_semanas() -> pd.DataFrame:
    """Una fila por semana guardada, con las mismas cifras que resumen_ejecutivo(semana), leyendo la base con dos consultas."""
    from backend import decision as D

    pred = _q("SELECT * FROM predicciones ORDER BY semana_base, municipio_norm, uf")
    obs = _q("""SELECT semana, municipio_norm, uf, num_incendios, riesgo_fuego_promedio, pm2_5_reanalise, deter_area_ha
                FROM observaciones_semanales WHERE semana IN (SELECT DISTINCT semana_base FROM predicciones)
                ORDER BY semana, municipio_norm, uf""")
    por_semana = {s: g.reset_index(drop=True) for s, g in obs.groupby("semana")}
    filas = []
    for s, p in pred.groupby("semana_base"):
        p = p.reset_index(drop=True)
        o = por_semana.get(s, obs.iloc[0:0])
        t = K.tabla_alertas(p, o)
        niveles = [D._nivel_cliente(bool(a), n) for a, n in zip(t["es_alerta"], t["nivel_focos"])]
        n_alertas, n_urgentes = int(t["es_alerta"].astype(bool).sum()), niveles.count("Urgente")
        kpis = {k["id"]: k for k in K.kpis_resultado(o, p, None, s)}
        estado, _ = D._estado_general(kpis, n_urgentes)
        deter = kpis["deforestacion_deter"]["valor"]
        filas.append(dict(semana=s, n_alertas=n_alertas, n_urgentes=n_urgentes, n_atencion=n_alertas - n_urgentes,
                          focos_7d=int(round(p["focos_7d"].sum())), deter_ha=None if deter is None else round(float(deter), 1),
                          estado_general=estado))
    return pd.DataFrame(filas, columns=["semana", "n_alertas", "n_urgentes", "n_atencion", "focos_7d", "deter_ha",
                                        "estado_general"])


COLUMNAS_HISTORIAL = ["semana", "focos_7d", "focos_30d", "nivel", "es_alerta", "clase_riesgo"]


def historial_municipio(municipio, uf) -> pd.DataFrame:
    """Semana a semana de un municipio (municipio = municipio_norm): focos esperados, nivel, alerta y clase de riesgo."""
    from backend import decision as D

    pred = _q("SELECT * FROM predicciones WHERE municipio_norm = ? AND uf = ? ORDER BY semana_base", (municipio, uf))
    obs = _q("SELECT semana, municipio_norm, uf, num_incendios FROM observaciones_semanales WHERE municipio_norm = ? AND uf = ?",
             (municipio, uf))
    filas = []
    for s, p in pred.groupby("semana_base"):
        r = K.tabla_alertas(p.reset_index(drop=True), obs[obs.semana == s]).iloc[0]
        filas.append(dict(semana=s, focos_7d=r["focos_7d"], focos_30d=r["focos_30d"],
                          nivel=D._nivel_cliente(bool(r["es_alerta"]), r["nivel_focos"]), es_alerta=bool(r["es_alerta"]),
                          clase_riesgo=r["clase_riesgo"] if pd.notna(r["clase_riesgo"]) else "Sin dato"))
    return pd.DataFrame(filas, columns=COLUMNAS_HISTORIAL)


# ---------------------------------------------------------------- incidentes (no cambian alertas, KPI ni predicciones)
TIPOS_INCIDENTE = ["Foco de incendio confirmado", "Humo visible", "Deforestación observada", "Quema no autorizada", "Otro"]
MAX_NOTA = 300
MAX_ABIERTOS = 500  # la app es pública: tope de avisos sin atender
COLUMNAS_INCIDENTES = ["id", "creado_en", "municipio_norm", "municipio", "uf", "tipo", "nota", "estado", "atendido_en",
                       "semana_referencia"]


def tipos_incidente() -> list[str]:
    return list(TIPOS_INCIDENTE)


def _limpiar_nota(nota) -> str:
    """Sin caracteres de control ni saltos de línea. El texto se guarda tal cual; quien lo muestra debe escaparlo."""
    texto = "".join(c if c.isprintable() else " " for c in str(nota or ""))
    return " ".join(texto.split())


def registrar_incidente(municipio, uf, tipo, nota="", semana_referencia=None) -> dict:
    """Guarda un aviso. Devuelve dict(ok, mensaje, id). No se piden datos personales."""
    def rechazo(mensaje):
        return dict(ok=False, mensaje=mensaje, id=None)

    if tipo not in TIPOS_INCIDENTE:
        return rechazo("Elija un tipo de aviso de la lista.")
    nota = _limpiar_nota(nota)
    if len(nota) > MAX_NOTA:
        return rechazo(f"La nota es demasiado larga: use hasta {MAX_NOTA} caracteres.")
    with _BLOQUEO:
        c = _conn()
        try:
            nombres = [r[0] for r in c.execute("SELECT municipio_norm FROM municipios WHERE uf = ?", (str(uf),)).fetchall()]
            norm = next((n for n in nombres if n.casefold() == str(municipio).strip().casefold()), None)
            if norm is None:
                return rechazo("Ese municipio no está en la lista del sistema.")
            semana = str(semana_referencia)[:10] if semana_referencia else c.execute(
                "SELECT MAX(semana_base) FROM predicciones").fetchone()[0]
            with c.transaccion():
                if c.motor == "postgres":
                    c.execute("SELECT pg_advisory_xact_lock(?)", (CANDADO_INCIDENTES,))
                abiertos = c.execute("SELECT COUNT(*) FROM incidentes WHERE estado = 'abierto'").fetchone()[0]
                if abiertos >= MAX_ABIERTOS:
                    return rechazo(f"Ya hay {abiertos} avisos sin atender, que es el máximo permitido ({MAX_ABIERTOS}). "
                                   "Marque como atendidos los que ya se revisaron y vuelva a intentar.")
                nuevo = c.execute("INSERT INTO incidentes (creado_en, municipio_norm, uf, tipo, nota, estado, semana_referencia) "
                                  "VALUES (?, ?, ?, ?, ?, 'abierto', ?) RETURNING id",
                                  (time.strftime("%Y-%m-%d %H:%M:%S"), norm, str(uf), tipo, nota, semana)).fetchone()[0]
        finally:
            c.close()
    return dict(ok=True, mensaje="Aviso guardado.", id=int(nuevo))


def listar_incidentes(estado=None, limite=100, municipio=None, uf=None) -> pd.DataFrame:
    """Avisos, del más reciente al más antiguo. limite=None trae todos."""
    from backend.decision import _nombre

    filtros, valores = [], []
    for columna, valor in (("estado", estado), ("municipio_norm", municipio), ("uf", uf)):
        if valor is not None:
            filtros.append(f"{columna} = ?")
            valores.append(valor)
    sql = ("SELECT id, creado_en, municipio_norm, uf, tipo, nota, estado, atendido_en, semana_referencia FROM incidentes"
           + (" WHERE " + " AND ".join(filtros) if filtros else "")
           + (" ORDER BY atendido_en DESC, id DESC" if estado == "atendido" else " ORDER BY creado_en DESC, id DESC"))
    if limite is not None:
        sql += " LIMIT ?"
        valores.append(int(limite))
    d = _q(sql, tuple(valores))
    d["municipio"] = [_nombre(m) for m in d["municipio_norm"]]
    return d[COLUMNAS_INCIDENTES]


def marcar_atendido(id) -> dict:  # noqa: A002  nombre pedido por el contrato
    with _BLOQUEO:
        c = _conn()
        try:
            with c.transaccion():
                n = c.execute("UPDATE incidentes SET estado = 'atendido', atendido_en = ? WHERE id = ? AND estado = 'abierto'",
                              (time.strftime("%Y-%m-%d %H:%M:%S"), int(id))).rowcount
        finally:
            c.close()
    if not n:
        return dict(ok=False, mensaje="Ese aviso no existe o ya estaba atendido.")
    return dict(ok=True, mensaje="Aviso marcado como atendido.")


def contar_incidentes_abiertos() -> int:
    return int(_q("SELECT COUNT(*) AS n FROM incidentes WHERE estado = 'abierto'")["n"].iloc[0])


# ---------------------------------------------------------------- capa de decisión (contrato de la entrega final)
from backend.decision import (confianza_modelo, estrategias, metricas_frentes, parametros_control,  # noqa: E402,F401
                              plan_por_estado, resumen_ejecutivo, resumen_post_ingesta, top_prioridades)

if "info_base" not in globals():  # si el servicio ya define info_base (capa de base de datos), esa manda
    from backend.decision import info_base  # noqa: E402,F401


if __name__ == "__main__":
    if "--crear-semilla" in sys.argv:
        print(crear_semilla())
    else:
        print("Uso: python backend/servicio.py --crear-semilla")
