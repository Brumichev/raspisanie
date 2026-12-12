"""Перенос существующей schedule_ready.db в PostgreSQL проекта."""

import argparse
import os
import sqlite3
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


IDENTITY_TABLES = (
    "semesters",
    "academic_weeks",
    "programs",
    "student_groups",
    "subjects",
    "teachers",
    "lesson_types",
    "classrooms",
    "schedule_entries",
)
IMPORT_TABLES = IDENTITY_TABLES + (
    "buildings",
    "floors",
    "lesson_times",
    "schedule_teachers",
    "schedule_classrooms",
)


def read_rows(db: sqlite3.Connection, table: str, columns: Sequence[str]):
    names = ", ".join('"' + name + '"' for name in columns)
    return db.execute("SELECT " + names + ' FROM "' + table + '"').fetchall()


def upsert(
    conn: psycopg.Connection,
    table: str,
    columns: Sequence[str],
    rows: Iterable[Tuple],
    key: str = "id",
) -> None:
    if not columns:
        return
    column_sql = ", ".join('"' + name + '"' for name in columns)
    placeholders = ", ".join(["%s"] * len(columns))
    update_columns = [name for name in columns if name != key]
    if update_columns:
        update_sql = ", ".join(
            '"' + name + '" = EXCLUDED."' + name + '"' for name in update_columns
        )
        conflict_sql = ' ON CONFLICT ("' + key + '") DO UPDATE SET ' + update_sql
    else:
        conflict_sql = ' ON CONFLICT ("' + key + '") DO NOTHING'
    with conn.cursor() as cursor:
        cursor.executemany(
            'INSERT INTO "'
            + table
            + '" ('
            + column_sql
            + ") VALUES ("
            + placeholders
            + ")"
            + conflict_sql,
            rows,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Перенос schedule_ready.db в PostgreSQL")
    parser.add_argument(
        "--source", required=True, help="Путь к существующей SQLite-базе расписания"
    )
    parser.add_argument(
        "--only-if-empty",
        action="store_true",
        help="Пропустить импорт, если в PostgreSQL уже есть данные",
    )
    args = parser.parse_args()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise SystemExit("Задай DATABASE_URL в окружении.")
    source_path = Path(args.source)
    if not source_path.is_file():
        raise SystemExit("Файл базы не найден: " + str(source_path))

    source = sqlite3.connect(source_path.resolve().as_uri() + "?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    try:
        with psycopg.connect(database_url, connect_timeout=5) as target:
            # Сериализуем запуски импортёра, включая проверку пустой базы.
            target.execute("LOCK TABLE semesters IN SHARE ROW EXCLUSIVE MODE")
            if args.only_if_empty:
                has_data = sql.SQL(" OR ").join(
                    sql.SQL("EXISTS (SELECT FROM {})").format(sql.Identifier(table))
                    for table in IMPORT_TABLES
                )
                if target.execute(sql.SQL("SELECT {}").format(has_data)).fetchone()[0]:
                    print("Импорт пропущен: в PostgreSQL уже есть данные.")
                    return

            source.execute("BEGIN")
            program_rows = read_rows(source, "programs", ["id", "code", "name", "education_level"])
            program_rows = [
                row
                for row in program_rows
                if row["education_level"] in ("бакалавриат", "специалитет")
            ]
            program_ids = {row["id"] for row in program_rows}
            groups = [
                row
                for row in read_rows(
                    source, "student_groups", ["id", "name", "course", "program_id", "source_page"]
                )
                if row["program_id"] in program_ids and 1 <= row["course"] <= 5
            ]
            group_ids = {row["id"] for row in groups}
            semester_rows = read_rows(
                source,
                "semesters",
                ["id", "academic_year", "semester_name", "date_from", "date_to"],
            )
            semester_ids = {row["id"] for row in semester_rows}
            classroom_rows = read_rows(
                source,
                "classrooms",
                ["id", "code", "room_number", "building", "floor", "map_x", "map_y"],
            )
            lesson_rows = [
                row
                for row in read_rows(
                    source,
                    "schedule_entries",
                    [
                        "id",
                        "semester_id",
                        "group_id",
                        "subject_id",
                        "lesson_type_id",
                        "classroom_id",
                        "day_of_week",
                        "lesson_number",
                        "subgroup",
                        "week_from",
                        "week_to",
                        "week_parity",
                        "notes",
                        "raw_text",
                        "source_page",
                        "is_active",
                    ],
                )
                if row["group_id"] in group_ids and row["semester_id"] in semester_ids
            ]
            lesson_ids = {row["id"] for row in lesson_rows}

            with target.cursor(row_factory=dict_row) as cursor:
                upsert(
                    target,
                    "semesters",
                    ["id", "academic_year", "semester_name", "date_from", "date_to"],
                    semester_rows,
                )
                weeks = read_rows(
                    source,
                    "academic_weeks",
                    ["id", "semester_id", "week_number", "date_from", "date_to", "week_type"],
                )
                upsert(
                    target,
                    "academic_weeks",
                    ["id", "semester_id", "week_number", "date_from", "date_to", "week_type"],
                    weeks,
                )
                upsert(target, "programs", ["id", "code", "name", "education_level"], program_rows)
                upsert(
                    target,
                    "student_groups",
                    ["id", "name", "course", "program_id", "source_page"],
                    groups,
                )
                upsert(
                    target,
                    "subjects",
                    ["id", "name"],
                    read_rows(source, "subjects", ["id", "name"]),
                )
                upsert(
                    target,
                    "teachers",
                    ["id", "full_name"],
                    read_rows(source, "teachers", ["id", "full_name"]),
                )
                upsert(
                    target,
                    "lesson_types",
                    ["id", "code", "name"],
                    read_rows(source, "lesson_types", ["id", "code", "name"]),
                )
                upsert(
                    target,
                    "lesson_times",
                    ["lesson_number", "start_time", "end_time"],
                    read_rows(source, "lesson_times", ["lesson_number", "start_time", "end_time"]),
                    key="lesson_number",
                )

                buildings = sorted({row["building"] for row in classroom_rows if row["building"]})
                for building in buildings:
                    cursor.execute(
                        "INSERT INTO buildings (name) VALUES (%s) ON CONFLICT (name) DO NOTHING",
                        (building,),
                    )
                building_ids = {
                    row["name"]: row["id"]
                    for row in cursor.execute("SELECT id, name FROM buildings").fetchall()
                }
                floor_pairs = sorted(
                    {
                        (building_ids[row["building"]], row["floor"])
                        for row in classroom_rows
                        if row["building"] and row["floor"] is not None
                    }
                )
                for building_id, number in floor_pairs:
                    cursor.execute(
                        "INSERT INTO floors (building_id, number) VALUES (%s, %s) ON CONFLICT (building_id, number) DO NOTHING",
                        (building_id, number),
                    )
                floor_ids = {
                    (row["building_id"], row["number"]): row["id"]
                    for row in cursor.execute(
                        "SELECT id, building_id, number FROM floors"
                    ).fetchall()
                }
                classrooms = [
                    (
                        row["id"],
                        row["code"],
                        row["room_number"],
                        floor_ids.get((building_ids.get(row["building"]), row["floor"])),
                        row["map_x"],
                        row["map_y"],
                    )
                    for row in classroom_rows
                ]
                upsert(
                    target,
                    "classrooms",
                    ["id", "code", "room_number", "floor_id", "map_x", "map_y"],
                    classrooms,
                )
                upsert(
                    target,
                    "schedule_entries",
                    [
                        "id",
                        "semester_id",
                        "group_id",
                        "subject_id",
                        "lesson_type_id",
                        "classroom_id",
                        "day_of_week",
                        "lesson_number",
                        "subgroup",
                        "week_from",
                        "week_to",
                        "week_parity",
                        "notes",
                        "raw_text",
                        "source_page",
                        "is_active",
                    ],
                    [
                        tuple(
                            bool(value) if index == 15 else value for index, value in enumerate(row)
                        )
                        for row in lesson_rows
                    ],
                )
                teacher_links = [
                    tuple(row)
                    for row in read_rows(
                        source, "schedule_teachers", ["schedule_entry_id", "teacher_id"]
                    )
                    if row["schedule_entry_id"] in lesson_ids
                ]
                room_links = [
                    tuple(row)
                    for row in read_rows(
                        source, "schedule_classrooms", ["schedule_entry_id", "classroom_id"]
                    )
                    if row["schedule_entry_id"] in lesson_ids
                ]
                for lesson_id, teacher_id in teacher_links:
                    cursor.execute(
                        "INSERT INTO schedule_teachers (schedule_entry_id, teacher_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (lesson_id, teacher_id),
                    )
                # Связь занятий и кабинетов имеет составной ключ.
                for lesson_id, classroom_id in room_links:
                    cursor.execute(
                        "INSERT INTO schedule_classrooms (schedule_entry_id, classroom_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (lesson_id, classroom_id),
                    )
                for table in IDENTITY_TABLES:
                    cursor.execute(
                        "SELECT setval(pg_get_serial_sequence(%s, 'id'), COALESCE((SELECT MAX(id) FROM \""
                        + table
                        + '"), 1), true)',
                        (table,),
                    )
            target.commit()
            print(
                "Перенесено групп: %d; занятий: %d; учебных недель: %d."
                % (len(groups), len(lesson_rows), len(weeks))
            )
    finally:
        source.close()


if __name__ == "__main__":
    main()
