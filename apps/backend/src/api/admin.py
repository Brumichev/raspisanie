import os
import secrets

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, PositiveInt

from src.api.routes import database_error
from src.infrastructure.database import DatabaseNotConfigured, connection


def require_admin(credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
    token = os.getenv("ADMIN_TOKEN", "")
    if not token:
        raise HTTPException(503, "Административный доступ выключен")
    if not credentials or not secrets.compare_digest(credentials.credentials.encode(), token.encode()):
        raise HTTPException(401, "Неверный ключ администратора")


router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


class RoomChange(BaseModel):
    room_id: PositiveInt
    expected_rooms: list[PositiveInt] = Field(max_length=100)


@router.get("/rooms")
def room_choices():
    try:
        with connection() as conn:
            return {"items": conn.execute("SELECT id, code FROM classrooms ORDER BY code").fetchall()}
    except (psycopg.Error, DatabaseNotConfigured) as error:
        raise database_error(error) from None


@router.put("/lessons/{lesson_id}/room")
def change_room(lesson_id: int, change: RoomChange):
    try:
        with connection() as conn, conn.transaction():
            lesson = conn.execute(
                "SELECT * FROM schedule_entries WHERE id = %s AND is_active FOR UPDATE", (lesson_id,)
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
            room = conn.execute("SELECT code FROM classrooms WHERE id = %s FOR UPDATE", (change.room_id,)).fetchone()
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
                   LIMIT 1""", {**lesson, "room": change.room_id},
            ).fetchone()
            if conflict and change.room_id not in old_ids:
                raise HTTPException(409, "На это время кабинет уже занят")
            conn.execute("DELETE FROM schedule_classrooms WHERE schedule_entry_id = %s", (lesson_id,))
            conn.execute("INSERT INTO schedule_classrooms (schedule_entry_id, classroom_id) VALUES (%s, %s)",
                         (lesson_id, change.room_id))
            conn.execute("UPDATE schedule_entries SET classroom_id = %s WHERE id = %s", (change.room_id, lesson_id))
            return {"room": room["code"]}
    except (psycopg.Error, DatabaseNotConfigured) as error:
        raise database_error(error) from None
