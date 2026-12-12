import json
from contextlib import contextmanager
from pathlib import Path
import re
from typing import Literal

import psycopg
from psycopg import sql
from fastapi import HTTPException
from pydantic import BaseModel, Field, PositiveInt, model_validator

from src.api.routes import database_error
from src.infrastructure.database import DatabaseNotConfigured, connection


@contextmanager
def db(write=False):
    try:
        with connection() as conn, conn.transaction():
            if write:
                # Serialize admin writes, including conflict checks.
                conn.execute("SELECT pg_advisory_xact_lock(1942026)")
            yield conn
    except psycopg.IntegrityError:
        raise HTTPException(
            409, "Запись уже существует, используется или содержит недопустимые ссылки"
        ) from None
    except (psycopg.Error, DatabaseNotConfigured) as error:
        raise database_error(error) from None


def audit(conn, action, entity, record_id):
    conn.execute(
        "INSERT INTO admin_audit (action, entity, record_id) VALUES (%s,%s,%s)",
        (action, entity, str(record_id)),
    )


class Lesson(BaseModel):
    semester_id: PositiveInt
    group_id: PositiveInt
    subject_id: PositiveInt
    lesson_type_id: PositiveInt | None = None
    day_of_week: int = Field(ge=1, le=5)
    lesson_number: int = Field(ge=1, le=7)
    subgroup: Literal[1, 2] | None = None
    week_from: PositiveInt | None = None
    week_to: PositiveInt | None = None
    week_parity: Literal["числитель", "знаменатель"] | None = None
    notes: str | None = Field(default=None, max_length=2000)
    teacher_ids: list[PositiveInt] = Field(default_factory=list, max_length=30)
    room_ids: list[PositiveInt] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def check_weeks(self):
        if self.week_from and self.week_to and self.week_from > self.week_to:
            raise ValueError("Начальная неделя позже конечной")
        return self


def lesson_data(conn, lesson_id):
    row = conn.execute(
        """SELECT se.*,
        ARRAY(SELECT teacher_id FROM schedule_teachers WHERE schedule_entry_id=se.id ORDER BY teacher_id) AS teacher_ids,
        COALESCE(NULLIF(ARRAY(SELECT classroom_id FROM schedule_classrooms WHERE schedule_entry_id=se.id ORDER BY classroom_id),
        ARRAY[]::integer[]), CASE WHEN se.classroom_id IS NOT NULL THEN ARRAY[se.classroom_id] ELSE ARRAY[]::integer[] END) AS room_ids
        FROM schedule_entries se WHERE se.id=%s AND se.is_active""",
        (lesson_id,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Занятие не найдено")
    return row


def save_lesson(conn, data, lesson_id=None):
    values = data.model_dump()
    values["teacher_ids"] = sorted(set(values["teacher_ids"]))
    values["room_ids"] = sorted(set(values["room_ids"]))
    params = {**values, "id": lesson_id or 0}
    weeks = conn.execute(
        """SELECT 1 FROM academic_weeks WHERE semester_id=%(semester_id)s
        AND week_number BETWEEN COALESCE(%(week_from)s::int,1) AND COALESCE(%(week_to)s::int,2147483647)
        AND week_type=COALESCE(%(week_parity)s::text,week_type) LIMIT 1""",
        params,
    ).fetchone()
    if not weeks:
        raise HTTPException(422, "В выбранном периоде нет учебных недель")
    conflict = conn.execute(
        """SELECT o.id FROM schedule_entries o JOIN academic_weeks w ON w.semester_id=o.semester_id
        WHERE o.is_active AND o.id<>%(id)s AND o.semester_id=%(semester_id)s
        AND o.day_of_week=%(day_of_week)s AND o.lesson_number=%(lesson_number)s
        AND w.week_number BETWEEN COALESCE(o.week_from,1) AND COALESCE(o.week_to,2147483647)
        AND w.week_number BETWEEN COALESCE(%(week_from)s::int,1) AND COALESCE(%(week_to)s::int,2147483647)
        AND w.week_type=COALESCE(o.week_parity,w.week_type)
        AND w.week_type=COALESCE(%(week_parity)s::text,w.week_type)
        AND ((o.group_id=%(group_id)s AND (o.subgroup IS NULL OR %(subgroup)s::int IS NULL OR o.subgroup=%(subgroup)s))
        OR EXISTS (SELECT 1 FROM schedule_teachers t WHERE t.schedule_entry_id=o.id AND t.teacher_id=ANY(%(teacher_ids)s::int[]))
        OR EXISTS (SELECT 1 FROM schedule_classrooms c WHERE c.schedule_entry_id=o.id AND c.classroom_id=ANY(%(room_ids)s::int[]))
        OR o.classroom_id=ANY(%(room_ids)s::int[])) LIMIT 1""",
        params,
    ).fetchone()
    if conflict:
        raise HTTPException(
            409, f"Конфликт группы, преподавателя или кабинета с занятием №{conflict['id']}"
        )
    fields = (
        "semester_id",
        "group_id",
        "subject_id",
        "lesson_type_id",
        "day_of_week",
        "lesson_number",
        "subgroup",
        "week_from",
        "week_to",
        "week_parity",
        "notes",
        "classroom_id",
    )
    values["classroom_id"] = values["room_ids"][0] if values["room_ids"] else None
    args = [values[k] for k in fields]
    if lesson_id is None:
        query = sql.SQL(
            "INSERT INTO schedule_entries ({},raw_text,source_page) VALUES ({},'Добавлено администратором',0) RETURNING id"
        ).format(
            sql.SQL(",").join(map(sql.Identifier, fields)),
            sql.SQL(",").join(sql.Placeholder() * len(fields)),
        )
        lesson_id = conn.execute(query, args).fetchone()["id"]
        action = "Добавление"
    else:
        lesson_data(conn, lesson_id)
        query = sql.SQL("UPDATE schedule_entries SET {} WHERE id=%s").format(
            sql.SQL(",").join(sql.SQL("{}=%s").format(sql.Identifier(k)) for k in fields)
        )
        conn.execute(query, args + [lesson_id])
        action = "Редактирование"
    for table, column, ids in (
        ("schedule_teachers", "teacher_id", values["teacher_ids"]),
        ("schedule_classrooms", "classroom_id", values["room_ids"]),
    ):
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE schedule_entry_id=%s").format(sql.Identifier(table)),
            (lesson_id,),
        )
        for value in ids:
            conn.execute(
                sql.SQL("INSERT INTO {} (schedule_entry_id,{}) VALUES (%s,%s)").format(
                    sql.Identifier(table), sql.Identifier(column)
                ),
                (lesson_id, value),
            )
    audit(conn, action, "Занятие", lesson_id)
    return {"id": lesson_id}


CATALOGS = {
    "subjects": ("name",),
    "teachers": ("full_name",),
    "programs": ("code", "name", "education_level"),
    "student_groups": ("name", "course", "program_id"),
    "classrooms": ("code", "room_number", "floor_id"),
    "lesson_types": ("code", "name"),
}
LABELS = {
    "subjects": "Дисциплины",
    "teachers": "Преподаватели",
    "programs": "Направления",
    "student_groups": "Группы",
    "classrooms": "Кабинеты",
    "lesson_types": "Типы занятий",
}


def catalog_fields(name):
    if name not in CATALOGS:
        raise HTTPException(404, "Справочник не найден")
    return CATALOGS[name]


def catalog_values(name, body):
    fields = catalog_fields(name)
    if set(body) != set(fields):
        raise HTTPException(422, "Неверный набор полей")
    values = []
    for field in fields:
        value = body[field]
        if field in ("course", "program_id", "floor_id"):
            if value is None and field == "floor_id":
                values.append(None)
                continue
            if type(value) is not int or value < 1 or (field == "course" and value > 5):
                raise HTTPException(422, "Недопустимое числовое значение")
        elif not isinstance(value, str) or not value.strip() or len(value) > 250:
            raise HTTPException(422, "Заполните текстовые поля (до 250 символов)")
        else:
            value = value.strip()
            if field == "education_level" and value not in ("бакалавриат", "специалитет"):
                raise HTTPException(422, "Недопустимый уровень образования")
        values.append(value)
    return fields, values


MAP_FILE = Path(__file__).resolve().parents[3] / "miniapp" / "korpus2-map.html"


def map_project(conn):
    baseline = json.loads(
        re.search(
            r'<script id="data" type="application/json">([\s\S]*?)</script>',
            MAP_FILE.read_text(encoding="utf-8"),
        ).group(1)
    )
    overrides = {
        r["item_id"]: r["data"]
        for r in conn.execute("SELECT item_id,data FROM admin_map_items").fetchall()
    }
    for floor in baseline["floors"]:
        for item in floor["items"]:
            if item["id"] in overrides and item["type"] == "room":
                item.update(overrides[item["id"]])
    return baseline


class MapRoom(BaseModel):
    code: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=180)
    note: str = Field(default="", max_length=500)
    x: float = Field(ge=0, le=1500, allow_inf_nan=False)
    y: float = Field(ge=0, le=1500, allow_inf_nan=False)
