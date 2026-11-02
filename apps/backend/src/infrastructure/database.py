import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Не задан DATABASE_URL")
    conn = psycopg.connect(database_url, row_factory=dict_row, connect_timeout=3)
    try:
        yield conn
    finally:
        conn.close()
