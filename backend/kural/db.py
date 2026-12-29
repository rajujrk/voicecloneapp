"""PostgreSQL access.

By default Kural runs its own private PostgreSQL (bundled binaries, data kept in
the Kural data folder). Set DATABASE_URL to use a server you manage yourself.
"""
import logging
import os
import tempfile
from pathlib import Path

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from . import config

log = logging.getLogger(__name__)
_pool: ConnectionPool | None = None
_server = None


def start() -> None:
    global _pool, _server
    url = config.DATABASE_URL
    if not url:
        import pixeltable_pgserver as pgserver
        from pixeltable_pgserver import postgres_server
        # The library puts its socket inside the data folder and does not quote the path, which breaks on
        # spaces ("Application Support" on macOS) and on long paths. A short temporary folder avoids both.
        if os.name != "nt":
            postgres_server.find_suitable_socket_dir = lambda *_: Path(tempfile.mkdtemp(prefix="kural-", dir="/tmp"))
        _server = pgserver.get_server(config.DATA_DIR / "postgres", cleanup_mode="stop")
        url = _server.get_uri()
    _pool = ConnectionPool(url, min_size=1, max_size=6, open=False,
                           kwargs={"row_factory": dict_row, "autocommit": True})
    _pool.open(wait=True, timeout=30)
    _migrate()


def stop() -> None:
    global _pool, _server
    if _pool:
        _pool.close()
        _pool = None
    if _server:
        _server.cleanup()
        _server = None


def _migrate() -> None:
    with _pool.connection() as c:
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                  "(name text PRIMARY KEY, applied_at timestamptz DEFAULT now())")
        done = {r["name"] for r in c.execute("SELECT name FROM schema_migrations")}
        for f in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
            if f.name in done:
                continue
            with c.transaction():
                c.execute(f.read_text(encoding="utf-8"))
                c.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
            log.info("applied migration %s", f.name)


def _wrap(v):
    return Jsonb(v) if isinstance(v, (dict, list)) else v


def query(sql: str, *args) -> list[dict]:
    with _pool.connection() as c:
        cur = c.execute(sql, [_wrap(a) for a in args])
        return cur.fetchall() if cur.description else []


def one(sql: str, *args) -> dict | None:
    rows = query(sql, *args)
    return rows[0] if rows else None


def insert(table: str, **values) -> dict:
    # table and column names always come from code in this package, never from a request
    cols = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    return one(f"INSERT INTO {table} ({cols}) VALUES ({marks}) RETURNING *", *values.values())


def settings() -> dict:
    return config.DEFAULT_SETTINGS | {r["key"]: r["value"] for r in query("SELECT * FROM settings")}


def save_settings(values: dict) -> dict:
    for k, v in values.items():
        with _pool.connection() as c:
            c.execute("INSERT INTO settings (key, value) VALUES (%s, %s) "
                      "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (k, Jsonb(v)))
    return settings()
