"""Применяет SQL-миграции перед запуском API."""

import os
from pathlib import Path

import psycopg


def main() -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise SystemExit("Не задан DATABASE_URL")

    migration_directory = Path(__file__).resolve().parents[3] / "database" / "migrations"
    migrations = sorted(migration_directory.glob("*.sql"))
    if not migrations:
        raise SystemExit("SQL-миграции не найдены: " + str(migration_directory))

    with psycopg.connect(database_url, connect_timeout=10) as connection:
        for migration in migrations:
            connection.execute(migration.read_text(encoding="utf-8"))
        connection.commit()


if __name__ == "__main__":
    main()
