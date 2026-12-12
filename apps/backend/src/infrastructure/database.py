import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pool: ConnectionPool | None = None
_pool_url: str | None = None


class DatabaseNotConfigured(RuntimeError):
    pass


@contextmanager
def database_pool():
    global _pool, _pool_url
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        yield
        return
    try:
        pool = ConnectionPool(
            conninfo=database_url,
            kwargs={"row_factory": dict_row, "connect_timeout": 3},
            min_size=4,
            max_size=16,
            timeout=3,
            open=False,
        )
    except psycopg.ProgrammingError:
        yield
        return
    pool.open()
    _pool, _pool_url = pool, database_url
    try:
        yield
    finally:
        _pool, _pool_url = None, None
        pool.close()


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise DatabaseNotConfigured("Не задан DATABASE_URL")
    if _pool is not None and _pool_url == database_url:
        with _pool.connection() as conn:
            yield conn
        return
    try:
        conn = psycopg.connect(database_url, row_factory=dict_row, connect_timeout=3)
    except psycopg.ProgrammingError:
        raise DatabaseNotConfigured("Некорректный DATABASE_URL") from None
    try:
        yield conn
    finally:
        conn.close()
