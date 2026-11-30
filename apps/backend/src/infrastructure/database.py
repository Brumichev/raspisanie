import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row


class DatabaseNotConfigured(RuntimeError):
    pass


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise DatabaseNotConfigured("Не задан DATABASE_URL")
    try:
        conn = psycopg.connect(database_url, row_factory=dict_row, connect_timeout=3)
    except psycopg.ProgrammingError:
        raise DatabaseNotConfigured("Некорректный DATABASE_URL") from None
    try:
        yield conn
    finally:
        conn.close()
