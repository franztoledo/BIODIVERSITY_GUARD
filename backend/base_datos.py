"""Base de datos comun de BIODIVERSITY-GUARD-Predict: conexion, esquema, ingesta semanal, prediccion y KPI de control.

Motor: PostgreSQL si existe la variable de entorno DATABASE_URL (por ejemplo Neon, con sslmode=require); si no, SQLite local.
Todo el acceso pasa por conectar(), que devuelve un objeto Conexion con la misma interfaz en los dos motores.

Flujo: el modulo de IA envia un CSV por semana -> ingestar_semana (validacion minima) -> predecir_semana (pipeline + modelos)
-> kpis_control (MAE movil de 4 semanas, recall de alerta, falsas alarmas y estado).
"""
import json
import os
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from backend import kpis as K  # noqa: E402
from ia_models.pipeline import CLAVE, COLUMNAS_CRUDAS, SEMANAS_HISTORIAL, cargar_modelos, cargar_parametros, predecir, transformar_semana  # noqa: E402

RUTA_DB = Path(__file__).resolve().parent / "biodiversity_guard.db"
RUTA_CRUDO = RAIZ / "datos" / "datasets_eda" / "dataset_panel_semanal_COMPLETO.csv"
DIR_SIMULADO = RAIZ / "datos" / "modulo_ia_simulado"

TEXTO = ["semana", "municipio_norm", "uf", "fuente_sisam"]
ENTERO = ["num_incendios", "deter_num_alertas", "deter_num_alertas_area_protegida", "dias_sisam", "dias_sin_lluvia_nasa"]
COLUMNAS_PANEL = ["semana", "municipio_norm", "uf", "lat", "lon", "num_incendios", "frp_total", "frp_promedio", "precipitacion_promedio",
                  "dias_sin_lluvia_promedio", "riesgo_fuego_promedio", "riesgo_fuego_max", "deter_num_alertas", "deter_area_ha",
                  "deter_num_alertas_area_protegida", "pm10_reanalise", "pm2_5_reanalise", "o3_reanalise", "no2_reanalise", "co_reanalise",
                  "so2_reanalise", "dias_sisam", "fuente_sisam", "T2M", "RH2M", "WS2M", "T2M_MAX", "precip_nasa_sem", "dias_sin_lluvia_nasa",
                  "precip_acum_30d", "precip_acum_120d"]
NO_NULAS = [c for c in COLUMNAS_CRUDAS if c != "riesgo_fuego_promedio"] + ["fuente_sisam"]
RANGOS = {"RH2M": (0, 100), "WS2M": (0, 100), "T2M": (-60, 60), "T2M_MAX": (-60, 70), "lat": (-90, 90), "lon": (-180, 180),
          "riesgo_fuego_promedio": (0, 1), "riesgo_fuego_max": (0, 1)}
NO_NEGATIVAS = ["num_incendios", "frp_total", "precip_nasa_sem", "precip_acum_30d", "precip_acum_120d", "dias_sin_lluvia_nasa", "deter_num_alertas", "deter_area_ha"]


TABLAS = ["municipios", "observaciones_semanales", "predicciones", "kpis_control", "modelos", "ingestas"]


def col_sql(nombre):
    """Nombre de columna para SQL. Entre comillas si tiene mayusculas (T2M...): PostgreSQL las pasaria a minusculas."""
    return nombre if nombre == nombre.lower() else f'"{nombre}"'


def esquema(motor="sqlite"):
    """Sentencias CREATE TABLE de las 6 tablas. Mismas tablas y columnas en los dos motores; cambian solo los tipos."""
    pg = motor == "postgres"
    texto = 'TEXT COLLATE "C"' if pg else "TEXT"   # "C": mismo orden de texto que SQLite
    real = "DOUBLE PRECISION" if pg else "REAL"     # REAL de PostgreSQL es de 4 bytes y perderia precision
    ident = "BIGSERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY AUTOINCREMENT"

    def tipo(c):
        return texto if c in TEXTO else ("INTEGER" if c in ENTERO else real)

    cols = ",\n    ".join(f"{col_sql(c)} {tipo(c)}" for c in COLUMNAS_PANEL)
    return [
        f"CREATE TABLE IF NOT EXISTS municipios (municipio_norm {texto} NOT NULL, uf {texto} NOT NULL, lat {real}, lon {real}, PRIMARY KEY (municipio_norm, uf))",
        f"CREATE TABLE IF NOT EXISTS observaciones_semanales (\n    {cols},\n    fecha_ingesta {texto} NOT NULL,\n    PRIMARY KEY (semana, municipio_norm, uf))",
        f"""CREATE TABLE IF NOT EXISTS predicciones (
    semana_base {texto} NOT NULL, municipio_norm {texto} NOT NULL, uf {texto} NOT NULL, focos_7d {real}, focos_30d {real},
    prob_bajo {real}, prob_moderado {real}, prob_alto {real}, prob_critico {real}, clase_riesgo {texto}, es_alerta INTEGER,
    modelo_version {texto}, fecha_prediccion {texto}, PRIMARY KEY (semana_base, municipio_norm, uf))""",
        f"CREATE TABLE IF NOT EXISTS kpis_control (semana_base {texto} PRIMARY KEY, mae_movil_4s {real}, recall_alerta {real}, falsas_alarmas {real}, estado {texto})",
        f"CREATE TABLE IF NOT EXISTS modelos (version {texto} NOT NULL, tarea {texto} NOT NULL, algoritmo {texto}, parametros {texto}, metricas {texto}, fecha {texto}, PRIMARY KEY (version, tarea))",
        f"CREATE TABLE IF NOT EXISTS ingestas (id {ident}, semana {texto}, filas INTEGER, estado {texto}, mensaje {texto}, fecha {texto})",
    ]


# ---------------------------------------------------------------- conexion
ErrorBase: tuple = (sqlite3.Error,)   # al abrir PostgreSQL se agrega psycopg.Error
_LIBRES: dict = {}                    # url -> [(conexion psycopg libre, momento en que se devolvio)]
_CANDADO_LIBRES = threading.Lock()
MAX_LIBRES = 3


def url_postgres():
    """DATABASE_URL si apunta a PostgreSQL; None si hay que usar SQLite."""
    u = (os.environ.get("DATABASE_URL") or "").strip()
    return u if u.startswith(("postgresql://", "postgres://")) else None


def es_postgres_local(url):
    return (urlparse(url).hostname or "localhost") in ("localhost", "127.0.0.1", "::1")


def _con_ssl(url):
    if es_postgres_local(url) or "sslmode=" in url:
        return url
    return url + ("&" if "?" in url else "?") + "sslmode=require"


def mas7_sql(columna):
    """Expresion SQL 'fecha + 7 dias' (texto AAAA-MM-DD) segun el motor de la base de la aplicacion."""
    if url_postgres():
        return f"to_char({columna}::date + 7, 'YYYY-MM-DD')"
    return f"date({columna}, '+7 days')"


def _abrir_postgres(url):
    global ErrorBase
    import psycopg   # importacion tardia: sin DATABASE_URL no se carga
    ErrorBase = (sqlite3.Error, psycopg.Error)
    with _CANDADO_LIBRES:
        libres = _LIBRES.get(url, [])
        while libres:
            cruda, desde = libres.pop()
            if cruda.closed:
                continue
            if time.time() - desde > 30:   # Neon suspende las conexiones inactivas: comprobar antes de reusar
                try:
                    cruda.execute("SELECT 1")
                    cruda.rollback()
                except psycopg.Error:
                    cruda.close()
                    continue
            return cruda
    # prepare_threshold=None: compatible con el pooler de Neon (modo transaccion)
    return psycopg.connect(_con_ssl(url), connect_timeout=20, prepare_threshold=None)


class Conexion:
    """Misma interfaz para SQLite y PostgreSQL. Los parametros se escriben con '?' en los dos."""

    def __init__(self, cruda, motor, url=None):
        self.cruda, self.motor, self.url = cruda, motor, url
        self._nivel = 0   # transacciones anidadas: solo confirma la de afuera

    def _sql(self, sql):
        return sql.replace("%", "%%").replace("?", "%s") if self.motor == "postgres" else sql

    def execute(self, sql, params=()):
        if self.motor == "postgres":
            return self.cruda.execute(self._sql(sql), tuple(params))
        return self.cruda.execute(sql, tuple(params))

    def executemany(self, sql, filas):
        filas = [tuple(None if isinstance(v, float) and v != v else v for v in f) for f in filas]  # NaN se guarda como NULL
        cur = self.cruda.cursor()
        cur.executemany(self._sql(sql), filas)
        return cur

    def leer(self, sql, params=(), parse_dates=None):
        """Consulta a DataFrame (el mismo armado en los dos motores)."""
        cur = self.execute(sql, params)
        df = pd.DataFrame.from_records(cur.fetchall(), columns=[d[0] for d in cur.description], coerce_float=True)
        for c in parse_dates or []:
            df[c] = pd.to_datetime(df[c])
        return df

    def commit(self):
        if self._nivel == 0:
            self.cruda.commit()

    def rollback(self):
        self.cruda.rollback()

    @contextmanager
    def transaccion(self):
        """Todo o nada: dentro del bloque los commit() no confirman; si hay una excepcion se deshace todo."""
        self._nivel += 1
        try:
            yield self
        except BaseException:
            self._nivel -= 1
            if self._nivel == 0:
                self.cruda.rollback()
            raise
        else:
            self._nivel -= 1
            if self._nivel == 0:
                self.cruda.commit()

    def __enter__(self):
        self._bloques = getattr(self, "_bloques", [])
        t = self.transaccion()
        t.__enter__()
        self._bloques.append(t)
        return self

    def __exit__(self, tipo, valor, traza):
        return self._bloques.pop().__exit__(tipo, valor, traza)

    def close(self):
        if self.cruda is None:
            return
        cruda, self.cruda = self.cruda, None
        if self.motor != "postgres":
            cruda.close()
            return
        try:
            cruda.rollback()
        except ErrorBase:
            cruda.close()
        with _CANDADO_LIBRES:
            libres = _LIBRES.setdefault(self.url, [])
            if not cruda.closed and len(libres) < MAX_LIBRES:
                libres.append((cruda, time.time()))
                return
        cruda.close()


# ---------------------------------------------------------------- incidentes reportados desde el dashboard
# Tabla aparte, fuera de TABLAS: no se copia desde la semilla, no la borra borrar_tablas() y no interviene en alertas ni KPI.
CANDADO_INCIDENTES = 727_3002   # candado de PostgreSQL para crear la tabla y para respetar el tope de abiertos


def esquema_incidentes(motor="sqlite"):
    """Sentencia que crea la tabla de incidentes. Las fechas son texto 'AAAA-MM-DD HH:MM:SS', como en las demás tablas."""
    pg = motor == "postgres"
    texto = 'TEXT COLLATE "C"' if pg else "TEXT"
    ident = "BIGSERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
    return (f"CREATE TABLE IF NOT EXISTS incidentes (id {ident}, creado_en {texto} NOT NULL, municipio_norm {texto} NOT NULL, "
            f"uf {texto} NOT NULL, tipo {texto} NOT NULL, nota {texto}, "
            f"estado {texto} NOT NULL CHECK (estado IN ('abierto', 'atendido')), atendido_en {texto}, semana_referencia {texto})")


def crear_tabla_incidentes(conn):
    """Crea la tabla si no existe. Se puede llamar muchas veces."""
    with conn.transaccion():
        if conn.motor == "postgres":
            conn.execute("SELECT pg_advisory_xact_lock(?)", (CANDADO_INCIDENTES,))
        conn.execute(esquema_incidentes(conn.motor))


def preparar_postgres_de_prueba():
    """Para las pruebas: si hay DATABASE_URL, exige que sea un servidor local y borra las tablas. Devuelve la URL o None (SQLite)."""
    url = url_postgres()
    if not url:
        print("Motor de la prueba: SQLite")
        return None
    if not es_postgres_local(url):
        raise SystemExit("Las pruebas borran las tablas: DATABASE_URL debe apuntar a un PostgreSQL local, no a la base en la nube.")
    c = conectar(url)
    try:
        borrar_tablas(c)
    finally:
        c.close()
    print("Motor de la prueba: PostgreSQL local")
    return url


def conectar(destino=None):
    """destino: ruta de un archivo SQLite, una URL postgresql://, o None (DATABASE_URL si existe; si no, RUTA_DB)."""
    destino = destino or url_postgres() or RUTA_DB
    if str(destino).startswith(("postgresql://", "postgres://")):
        return Conexion(_abrir_postgres(str(destino)), "postgres", str(destino))
    return Conexion(sqlite3.connect(str(destino)), "sqlite")


def crear_tablas(conn):
    with conn.transaccion():
        for sentencia in esquema(conn.motor):
            conn.execute(sentencia)


def borrar_tablas(conn):
    """Borra las 6 tablas. En un PostgreSQL que no es local exige BG_PERMITIR_BORRAR=1 si ya tiene datos."""
    if conn.motor == "postgres" and not es_postgres_local(conn.url) and os.environ.get("BG_PERMITIR_BORRAR") != "1":
        hay = conn.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'observaciones_semanales'").fetchone()[0]
        if hay and conn.execute("SELECT COUNT(*) FROM observaciones_semanales").fetchone()[0]:
            conn.rollback()
            raise RuntimeError("La base PostgreSQL remota ya tiene datos y no se borra. Si de verdad quiere recrearla, defina BG_PERMITIR_BORRAR=1.")
    with conn.transaccion():
        for tabla in TABLAS:
            conn.execute(f"DROP TABLE IF EXISTS {tabla}")


def _ahora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _guardar_observaciones(conn, df):
    df = df[COLUMNAS_PANEL].copy()
    df["semana"] = pd.to_datetime(df["semana"]).dt.strftime("%Y-%m-%d")
    df["fecha_ingesta"] = _ahora()
    columnas = list(df.columns)
    filas = [tuple(None if (isinstance(v, float) and np.isnan(v)) else (v.item() if hasattr(v, "item") else v) for v in fila) for fila in df.itertuples(index=False, name=None)]
    conn.executemany(f"INSERT INTO observaciones_semanales ({', '.join(map(col_sql, columnas))}) VALUES ({', '.join('?' * len(columnas))})", filas)


def cargar_municipios_y_historial(conn, hasta="2025-12-29", ruta_crudo=RUTA_CRUDO):
    """Carga municipios y el historial crudo hasta la semana `hasta` (inclusive)."""
    crudo = pd.read_csv(ruta_crudo, parse_dates=["semana"])
    muni = crudo.sort_values("semana").groupby(CLAVE, as_index=False)[["lat", "lon"]].first()
    conn.executemany("INSERT INTO municipios (municipio_norm, uf, lat, lon) VALUES (?, ?, ?, ?) "
                     "ON CONFLICT (municipio_norm, uf) DO UPDATE SET lat = excluded.lat, lon = excluded.lon",
                     list(muni[["municipio_norm", "uf", "lat", "lon"]].itertuples(index=False, name=None)))
    hist = crudo[crudo["semana"] <= pd.Timestamp(hasta)]
    _guardar_observaciones(conn, hist)
    conn.execute("INSERT INTO ingestas (semana, filas, estado, mensaje, fecha) VALUES (?, ?, ?, ?, ?)", (str(hasta), len(hist), "carga_inicial", f"historial 2022 a {hasta}", _ahora()))
    conn.commit()
    return crudo, len(muni), len(hist)


def cargar_tabla_modelos(conn, meta):
    for tarea, info in meta["modelos"].items():
        conn.execute("INSERT INTO modelos (version, tarea, algoritmo, parametros, metricas, fecha) VALUES (?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT (version, tarea) DO UPDATE SET algoritmo = excluded.algoritmo, parametros = excluded.parametros, "
                     "metricas = excluded.metricas, fecha = excluded.fecha",
                     (meta["version_modelos"], tarea, info["algoritmo"] + (f" ({info['tratamiento_desbalance']})" if info.get("tratamiento_desbalance") else ""),
                      json.dumps(info["parametros"], ensure_ascii=False), json.dumps(info["metricas"], ensure_ascii=False), meta["fecha_entrenamiento"]))
    conn.commit()


def ultima_semana(conn):
    r = conn.execute("SELECT MAX(semana) FROM observaciones_semanales").fetchone()[0]
    return pd.Timestamp(r) if r else None


def _registrar(conn, semana, filas, estado, mensaje):
    conn.execute("INSERT INTO ingestas (semana, filas, estado, mensaje, fecha) VALUES (?, ?, ?, ?, ?)", (semana, int(filas), estado, mensaje, _ahora()))
    conn.commit()


def validar_archivo(conn, ruta_csv, semana_esperada=None):
    """Validacion minima. Devuelve (DataFrame o None, semana o None, mensaje de error o None).

    semana_esperada: si se da (correccion de la ultima semana), el archivo debe ser exactamente de esa semana en lugar de la siguiente."""
    try:
        df = pd.read_csv(ruta_csv)
    except Exception as e:  # archivo ilegible
        return None, None, f"no se pudo leer el archivo: {e}"
    faltan = [c for c in COLUMNAS_PANEL if c not in df.columns]
    if faltan:
        return None, None, f"columnas faltantes: {faltan}"
    df = df[COLUMNAS_PANEL].copy()
    # tipos numericos
    for c in [c for c in COLUMNAS_PANEL if c not in TEXTO]:
        convertido = pd.to_numeric(df[c], errors="coerce")
        if (convertido.isna() & df[c].notna()).any():
            return None, None, f"la columna {c} tiene valores no numericos"
        df[c] = convertido
    nulos = [c for c in NO_NULAS if df[c].isna().any()]
    if nulos:
        return None, None, f"valores nulos en columnas obligatorias: {nulos}"
    try:
        semanas = pd.to_datetime(df["semana"])
    except Exception:
        return None, None, "la columna semana no tiene fechas validas"
    if semanas.nunique() != 1:
        return None, None, "el archivo debe tener una sola semana"
    semana = semanas.iloc[0]
    if semana.dayofweek != 0:
        return None, None, f"la semana {semana.date()} no empieza en lunes"
    df["semana"] = semanas
    # rangos
    if (df["RH2M"] < 0).any() or (df["RH2M"] > 100).any():
        return None, None, f"humedad fuera de rango (0 a 100): maximo {df['RH2M'].max()}"
    for c, (lo, hi) in RANGOS.items():
        if ((df[c] < lo) | (df[c] > hi)).any():
            return None, None, f"{c} fuera de rango ({lo} a {hi})"
    for c in NO_NEGATIVAS:
        if (df[c] < 0).any():
            return None, None, f"{c} tiene valores negativos"
    # claves duplicadas y municipios conocidos
    if df.duplicated(CLAVE).any():
        return None, None, "claves (municipio_norm, uf) duplicadas en el archivo"
    conocidos = conn.leer("SELECT municipio_norm, uf FROM municipios")
    union = df[CLAVE].merge(conocidos.assign(_ok=1), on=CLAVE, how="left")
    if union["_ok"].isna().any():
        return None, None, f"municipios desconocidos: {union.loc[union['_ok'].isna(), 'municipio_norm'].head(5).tolist()}"
    if len(df) != len(conocidos):
        return None, None, f"faltan municipios: {len(df)} filas de {len(conocidos)}"
    if semana_esperada is not None:
        esperada = pd.Timestamp(semana_esperada)
        if semana != esperada:
            return None, semana, f"solo se puede corregir la última semana cargada ({esperada.date()}); el archivo es de la semana {semana.date()}"
        return df, semana, None
    # semana siguiente a la ultima guardada
    ultima = ultima_semana(conn)
    if ultima is not None and semana != ultima + pd.Timedelta(weeks=1):
        return None, None, f"la semana {semana.date()} no es la siguiente a la ultima guardada ({ultima.date()}); se esperaba {(ultima + pd.Timedelta(weeks=1)).date()}"
    return df, semana, None


def ingestar_semana(conn, ruta_csv):
    """Valida y guarda una semana. Si falla no guarda nada y lo registra en `ingestas`. Devuelve (ok, mensaje, filas)."""
    df, semana, error = validar_archivo(conn, ruta_csv)
    if error:
        _registrar(conn, None if semana is None else str(semana.date()), 0, "rechazada", f"{Path(ruta_csv).name}: {error}")
        return False, error, 0
    try:
        with conn:
            _guardar_observaciones(conn, df)
    except ErrorBase as e:
        conn.rollback()
        _registrar(conn, str(semana.date()), 0, "rechazada", f"{Path(ruta_csv).name}: error de base de datos: {e}")
        return False, str(e), 0
    _registrar(conn, str(semana.date()), len(df), "aceptada", Path(ruta_csv).name)
    return True, "ok", len(df)


_CACHE = {}


def _modelos():
    if "m" not in _CACHE:
        _CACHE["m"], _CACHE["p"] = cargar_modelos(), cargar_parametros()
    return _CACHE["m"], _CACHE["p"]


def leer_historial(conn, semana):
    s = pd.Timestamp(semana)
    ini = (s - pd.Timedelta(weeks=SEMANAS_HISTORIAL)).strftime("%Y-%m-%d")
    df = conn.leer("SELECT * FROM observaciones_semanales WHERE semana BETWEEN ? AND ? ORDER BY semana, municipio_norm, uf", (ini, s.strftime("%Y-%m-%d")), parse_dates=["semana"])
    return df


def predecir_semana(conn, semana):
    """Lee el historial de la base, transforma, predice y guarda en `predicciones`. Despues calcula el KPI de la semana base anterior."""
    modelos, P = _modelos()
    semana = pd.Timestamp(semana)
    X = transformar_semana(leer_historial(conn, semana), semana, parametros=P, meta=modelos["meta"])
    R = predecir(X, modelos)
    R["semana_base"] = R["semana_base"].dt.strftime("%Y-%m-%d")
    R["fecha_prediccion"] = _ahora()
    cols = ["semana_base", "municipio_norm", "uf", "focos_7d", "focos_30d", "prob_bajo", "prob_moderado", "prob_alto", "prob_critico", "clase_riesgo", "es_alerta", "modelo_version", "fecha_prediccion"]
    with conn:
        conn.execute("DELETE FROM predicciones WHERE semana_base = ?", (semana.strftime("%Y-%m-%d"),))
        conn.executemany(f"INSERT INTO predicciones ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                         [tuple(v.item() if hasattr(v, "item") else v for v in f) for f in R[cols].itertuples(index=False, name=None)])
    calcular_kpis(conn, semana - pd.Timedelta(weeks=1))
    return R


def _pares_predicho_real(conn, hasta, semanas):
    """Predicciones a 7 dias y focos observados la semana siguiente, de las `semanas` semanas base que terminan en `hasta`."""
    ini = (hasta - pd.Timedelta(weeks=semanas - 1)).strftime("%Y-%m-%d")
    sig = "to_char(p.semana_base::date + 7, 'YYYY-MM-DD')" if conn.motor == "postgres" else "date(p.semana_base, '+7 days')"
    return conn.leer(f"""SELECT p.semana_base, p.municipio_norm, p.uf, p.focos_7d AS predicho, o.num_incendios AS real
                         FROM predicciones p
                         JOIN observaciones_semanales o ON o.municipio_norm = p.municipio_norm AND o.uf = p.uf AND o.semana = {sig}
                         WHERE p.semana_base BETWEEN ? AND ?
                         ORDER BY p.semana_base, p.municipio_norm, p.uf""", (ini, hasta.strftime("%Y-%m-%d")))


def calcular_kpis(conn, semana_base):
    """KPI de control de `semana_base` (cuando ya existe la semana siguiente) con las mismas ventanas, umbrales y regla de estado
    que usa el dashboard: kpis.umbrales_control() y kpis.kpis_control(). Si la semana no tiene la ventana completa, no se guarda fila."""
    s = pd.Timestamp(semana_base)
    clave = s.strftime("%Y-%m-%d")
    u = K.umbrales_control()
    # la fila de `s` usa hasta ventana_recall_fa semanas y la regla de dos semanas seguidas mira ademas la anterior
    d = _pares_predicho_real(conn, s, max(u["ventana_mae"], u["ventana_recall_fa"]) + 1)
    if d.empty or clave not in set(d["semana_base"]):
        return None
    t = K.kpis_control(d[["semana_base", "real", "predicho"]])
    fila = t[t["semana_base"] == clave]
    with conn.transaccion():
        conn.execute("DELETE FROM kpis_control WHERE semana_base = ?", (clave,))
        if fila.empty:
            return None
        f = fila.iloc[0]
        valores = [None if pd.isna(f[c]) else float(f[c]) for c in ("mae_movil_4s", "recall_alerta", "falsas_alarmas")]
        conn.execute("INSERT INTO kpis_control (semana_base, mae_movil_4s, recall_alerta, falsas_alarmas, estado) VALUES (?, ?, ?, ?, ?)",
                     (clave, *valores, str(f["estado"])))
    return str(f["estado"])
