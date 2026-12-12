import os
import secrets

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, PositiveInt

from src.api.routes import database_error
from src.api.admin_service import (
    db,
    audit,
    Lesson,
    lesson_data,
    save_lesson,
    CATALOGS,
    LABELS,
    catalog_fields,
    catalog_values,
    map_project,
    MapRoom,
)
from psycopg import sql
from psycopg.types.json import Jsonb
from src.infrastructure.database import DatabaseNotConfigured, connection


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
):
    token = os.getenv("ADMIN_TOKEN", "")
    if not token:
        raise HTTPException(503, "Административный доступ выключен")
    if not credentials or not secrets.compare_digest(
        credentials.credentials.encode(), token.encode()
    ):
        raise HTTPException(401, "Неверный ключ администратора")


router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


class RoomChange(BaseModel):
    room_id: PositiveInt
    expected_rooms: list[PositiveInt] = Field(max_length=100)


@router.get("/rooms")
def room_choices():
    try:
        with connection() as conn:
            return {
                "items": conn.execute("SELECT id, code FROM classrooms ORDER BY code").fetchall()
            }
    except (psycopg.Error, DatabaseNotConfigured) as error:
        raise database_error(error) from None


@router.put("/lessons/{lesson_id}/room")
def change_room(lesson_id: int, change: RoomChange):
    try:
        with db(write=True) as conn:
            lesson = conn.execute(
                "SELECT * FROM schedule_entries WHERE id = %s AND is_active FOR UPDATE",
                (lesson_id,),
            ).fetchone()
            if not lesson:
                raise HTTPException(404, "Занятие не найдено")
            linked = conn.execute(
                "SELECT classroom_id FROM schedule_classrooms WHERE schedule_entry_id = %s ORDER BY classroom_id",
                (lesson_id,),
            ).fetchall()
            old_ids = [row["classroom_id"] for row in linked]
            if not old_ids and lesson["classroom_id"] is not None:
                old_ids = [lesson["classroom_id"]]
            if old_ids != sorted(change.expected_rooms):
                raise HTTPException(409, "Кабинет уже изменён. Загрузите расписание ещё раз.")
            room = conn.execute(
                "SELECT code FROM classrooms WHERE id = %s FOR UPDATE", (change.room_id,)
            ).fetchone()
            if not room:
                raise HTTPException(404, "Кабинет не найден")
            conflict = conn.execute(
                """SELECT 1 FROM schedule_entries other
                   LEFT JOIN schedule_classrooms sc ON sc.schedule_entry_id = other.id
                   JOIN academic_weeks w ON w.semester_id = other.semester_id
                   WHERE other.id <> %(id)s AND other.is_active
                     AND other.semester_id = %(semester_id)s AND other.day_of_week = %(day_of_week)s
                     AND other.lesson_number = %(lesson_number)s
                     AND COALESCE(sc.classroom_id, other.classroom_id) = %(room)s
                     AND w.week_number BETWEEN COALESCE(other.week_from, 1) AND COALESCE(other.week_to, 2147483647)
                     AND w.week_number BETWEEN COALESCE(%(week_from)s::int, 1) AND COALESCE(%(week_to)s::int, 2147483647)
                     AND w.week_type = COALESCE(other.week_parity, w.week_type)
                     AND w.week_type = COALESCE(%(week_parity)s::text, w.week_type)
                   LIMIT 1""",
                {**lesson, "room": change.room_id},
            ).fetchone()
            if conflict and change.room_id not in old_ids:
                raise HTTPException(409, "На это время кабинет уже занят")
            conn.execute(
                "DELETE FROM schedule_classrooms WHERE schedule_entry_id = %s", (lesson_id,)
            )
            conn.execute(
                "INSERT INTO schedule_classrooms (schedule_entry_id, classroom_id) VALUES (%s, %s)",
                (lesson_id, change.room_id),
            )
            conn.execute(
                "UPDATE schedule_entries SET classroom_id = %s WHERE id = %s",
                (change.room_id, lesson_id),
            )
            audit(conn, "Изменение кабинета", "Занятие", lesson_id)
            return {"room": room["code"]}
    except (psycopg.Error, DatabaseNotConfigured) as error:
        raise database_error(error) from None


@router.get("/catalogs")
def catalogs():
    return {
        "items": [
            {"id": name, "name": LABELS[name], "fields": list(fields)}
            for name, fields in CATALOGS.items()
        ]
    }


@router.get("/choices")
def choices():
    with db() as conn:
        result = {
            name: conn.execute(
                sql.SQL("SELECT * FROM {} ORDER BY id").format(sql.Identifier(name))
            ).fetchall()
            for name in CATALOGS
        }
        for name in ("semesters", "floors", "buildings"):
            result[name] = conn.execute(
                sql.SQL("SELECT * FROM {} ORDER BY id").format(sql.Identifier(name))
            ).fetchall()
        return result


@router.get("/lessons/{lesson_id}")
def get_lesson(lesson_id: int):
    with db() as conn:
        return lesson_data(conn, lesson_id)


@router.post("/lessons", status_code=201)
def create_lesson(data: Lesson):
    with db(write=True) as conn:
        return save_lesson(conn, data)


@router.put("/lessons/{lesson_id}")
def update_lesson(lesson_id: int, data: Lesson):
    with db(write=True) as conn:
        return save_lesson(conn, data, lesson_id)


@router.delete("/lessons/{lesson_id}")
def delete_lesson(lesson_id: int):
    with db(write=True) as conn:
        lesson_data(conn, lesson_id)
        conn.execute("UPDATE schedule_entries SET is_active=false WHERE id=%s", (lesson_id,))
        audit(conn, "Удаление", "Занятие", lesson_id)
        return {"id": lesson_id}


@router.get("/catalogs/{name}")
def get_catalog(name: str):
    catalog_fields(name)
    with db() as conn:
        return {
            "items": conn.execute(
                sql.SQL("SELECT * FROM {} ORDER BY id").format(sql.Identifier(name))
            ).fetchall()
        }


@router.post("/catalogs/{name}", status_code=201)
def add_catalog(name: str, data: dict):
    fields, values = catalog_values(name, data)
    with db(write=True) as conn:
        row = conn.execute(
            sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
                sql.Identifier(name),
                sql.SQL(",").join(map(sql.Identifier, fields)),
                sql.SQL(",").join([sql.Placeholder() for _ in fields]),
            ),
            values,
        ).fetchone()
        audit(conn, "Добавление", LABELS[name], row["id"])
        return row


@router.put("/catalogs/{name}/{record_id}")
def update_catalog(name: str, record_id: int, data: dict):
    fields, values = catalog_values(name, data)
    with db(write=True) as conn:
        row = conn.execute(
            sql.SQL("UPDATE {} SET {} WHERE id=%s RETURNING id").format(
                sql.Identifier(name),
                sql.SQL(",").join(sql.SQL("{}=%s").format(sql.Identifier(f)) for f in fields),
            ),
            values + [record_id],
        ).fetchone()
        if not row:
            raise HTTPException(404, "Запись не найдена")
        audit(conn, "Редактирование", LABELS[name], record_id)
        return row


@router.delete("/catalogs/{name}/{record_id}")
def delete_catalog(name: str, record_id: int):
    catalog_fields(name)
    with db(write=True) as conn:
        row = conn.execute(
            sql.SQL("DELETE FROM {} WHERE id=%s RETURNING id").format(sql.Identifier(name)),
            (record_id,),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Запись не найдена")
        audit(conn, "Удаление", LABELS[name], record_id)
        return row


@router.put("/map/{item_id}")
def edit_map(item_id: str, data: MapRoom):
    with db(write=True) as conn:
        project = map_project(conn)
        if not any(
            i["id"] == item_id and i["type"] == "room"
            for f in project["floors"]
            for i in f["items"]
        ):
            raise HTTPException(404, "Помещение на карте не найдено")
        conn.execute(
            """INSERT INTO admin_map_items (item_id,data) VALUES (%s,%s)
                        ON CONFLICT (item_id) DO UPDATE SET data=EXCLUDED.data""",
            (item_id, Jsonb(data.model_dump())),
        )
        audit(conn, "Редактирование", "Карта", item_id)
        return {"id": item_id}


@router.get("/audit")
def audit_log():
    with db() as conn:
        return {
            "items": conn.execute("SELECT * FROM admin_audit ORDER BY id DESC LIMIT 200").fetchall()
        }


public_map_router = APIRouter()


@public_map_router.get("/api/v1/building-map")
def building_map():
    with db() as conn:
        return map_project(conn)
