"""Carga la base semilla (SQLite) en PostgreSQL. Idempotente: las filas que ya existen no se tocan ni se duplican.

Uso (la URL va por variable de entorno, nunca por argumento ni en el codigo):
    DATABASE_URL="postgresql://..." python backend/migrar_a_postgres.py [ruta_de_la_semilla]
"""
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from backend.base_datos import TABLAS, col_sql, conectar, crear_tablas, url_postgres  # noqa: E402

SEMILLA = RAIZ / "backend" / "semilla" / "biodiversity_guard_semilla.db"
LOTE = 5000                 # filas por lote al leer la semilla (memoria acotada)
CANDADO = 727_3001          # candado de PostgreSQL para que dos procesos no migren a la vez


def conteos(conn) -> dict:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLAS}


def migrar(url=None, semilla=SEMILLA, imprimir=print) -> dict:
    """Copia las 6 tablas de la semilla a PostgreSQL en una sola transaccion. Devuelve {"antes": {...}, "despues": {...}}."""
    url = url or url_postgres()
    if not url:
        raise RuntimeError("Defina DATABASE_URL (postgresql://...) para migrar.")
    semilla = Path(semilla)
    if not semilla.exists():
        raise FileNotFoundError(f"No existe la semilla: {semilla}")
    t0 = time.time()
    origen = conectar(semilla)
    destino = conectar(url)
    try:
        with destino.transaccion():
            destino.execute("SELECT pg_advisory_xact_lock(?)", (CANDADO,))
            crear_tablas(destino)
            antes = conteos(destino)
            for tabla in TABLAS:
                cur = origen.execute(f"SELECT * FROM {tabla}")
                columnas = ", ".join(col_sql(d[0]) for d in cur.description)
                temporal = f"tmp_{tabla}"
                destino.execute(f"CREATE TEMPORARY TABLE {temporal} (LIKE {tabla}) ON COMMIT DROP")
                with destino.cruda.cursor() as c, c.copy(f"COPY {temporal} ({columnas}) FROM STDIN") as copia:
                    while True:
                        filas = cur.fetchmany(LOTE)
                        if not filas:
                            break
                        for fila in filas:
                            copia.write_row(fila)
                destino.execute(f"INSERT INTO {tabla} ({columnas}) SELECT {columnas} FROM {temporal} ON CONFLICT DO NOTHING")
            # el contador de ingestas debe seguir despues del mayor id copiado
            destino.execute("SELECT setval(pg_get_serial_sequence('ingestas', 'id'), GREATEST((SELECT COALESCE(MAX(id), 1) FROM ingestas), 1))")
            despues = conteos(destino)
    finally:
        origen.close()
        destino.close()
    if imprimir:
        imprimir(f"{'tabla':<26}{'antes':>10}{'despues':>10}{'nuevas':>10}")
        for t in TABLAS:
            imprimir(f"{t:<26}{antes[t]:>10,}{despues[t]:>10,}{despues[t] - antes[t]:>10,}")
        imprimir(f"Migración terminada en {time.time() - t0:,.1f} s")
    return {"antes": antes, "despues": despues}


if __name__ == "__main__":
    migrar(semilla=sys.argv[1] if len(sys.argv) > 1 else SEMILLA)
