import logging
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from psycopg import Error as PsycopgError, InterfaceError, OperationalError
from psycopg.errors import UndefinedTable

from src.infrastructure.database import DatabaseNotConfigured, connection

router = APIRouter()
logger = logging.getLogger(__name__)


def database_error(error: Exception) -> HTTPException:
    logger.error(
        "Database error: %s (SQLSTATE %s)", type(error).__name__, getattr(error, "sqlstate", None)
    )
    if isinstance(error, (DatabaseNotConfigured, InterfaceError, OperationalError, UndefinedTable)):
        return HTTPException(
            status_code=503,
            detail={
                "code": "database_unavailable",
                "message": "База расписания временно недоступна.",
            },
        )
    return HTTPException(
        status_code=500,
        detail={
            "code": "database_query_failed",
            "message": "Сервер не смог получить данные расписания.",
        },
    )


@router.get("/health")
def health():
    try:
        with connection() as conn:
            conn.execute("SELECT id FROM schedule_entries LIMIT 0")
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {"status": "ok"}


@router.get("/api/v1/courses")
def courses():
    try:
        with connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT course FROM student_groups ORDER BY course"
            ).fetchall()
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {"items": [{"course": row["course"]} for row in rows]}


@router.get("/api/v1/directions")
def directions(course: int = Query(ge=1, le=5)):
    try:
        with connection() as conn:
            rows = conn.execute(
                """SELECT DISTINCT p.id, p.code, COALESCE(p.name, p.code) AS name, p.education_level
                   FROM programs p JOIN student_groups g ON g.program_id = p.id
                   WHERE g.course = %s ORDER BY name""",
                (course,),
            ).fetchall()
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {"items": rows}


@router.get("/api/v1/groups")
def groups(
    course: int = Query(ge=1, le=5), direction_id: Optional[int] = Query(default=None, ge=1)
):
    sql = """SELECT g.id, g.name, g.course, p.id AS direction_id, p.code AS direction_code,
                    COALESCE(p.name, p.code) AS direction_name, p.education_level
             FROM student_groups g JOIN programs p ON p.id = g.program_id
             WHERE g.course = %s"""
    params = [course]
    if direction_id is not None:
        sql += " AND p.id = %s"
        params.append(direction_id)
    sql += " ORDER BY g.name"
    try:
        with connection() as conn:
            rows = conn.execute(sql, params).fetchall()
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {"items": rows}


def lessons_for_date(conn, group_id: int, target: date, subgroup: Optional[int]):
    week = conn.execute(
        """SELECT w.semester_id, w.week_number, w.week_type FROM academic_weeks w
           JOIN semesters s ON s.id = w.semester_id
           WHERE %s BETWEEN w.date_from AND w.date_to AND %s BETWEEN s.date_from AND s.date_to
           ORDER BY w.week_number, w.semester_id LIMIT 1""",
        (target, target),
    ).fetchone()
    if week is None:
        return None, []
    rows = conn.execute(
        """SELECT se.id, se.day_of_week, se.lesson_number, lt.start_time, lt.end_time,
                  COALESCE(array_agg(DISTINCT c.id ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL),
                           ARRAY[]::integer[]) AS room_ids,
                  s.name AS subject, ty.code AS lesson_type_code, ty.name AS lesson_type,
                  se.subgroup, se.notes,
                  string_agg(DISTINCT t.full_name, ', ' ORDER BY t.full_name) AS teachers,
                  string_agg(DISTINCT c.code, ', ' ORDER BY c.code) AS classrooms
           FROM schedule_entries se
           JOIN subjects s ON s.id = se.subject_id
           JOIN lesson_times lt ON lt.lesson_number = se.lesson_number
           LEFT JOIN lesson_types ty ON ty.id = se.lesson_type_id
           LEFT JOIN schedule_teachers st ON st.schedule_entry_id = se.id
           LEFT JOIN teachers t ON t.id = st.teacher_id
           LEFT JOIN schedule_classrooms sc ON sc.schedule_entry_id = se.id
           LEFT JOIN classrooms c ON c.id = COALESCE(sc.classroom_id, se.classroom_id)
           WHERE se.group_id = %s AND se.semester_id = %s
             AND se.day_of_week = %s AND se.is_active = TRUE
             AND (se.week_from IS NULL OR se.week_from <= %s)
             AND (se.week_to IS NULL OR se.week_to >= %s)
             AND (se.week_parity IS NULL OR se.week_parity = %s)
             AND (%s::integer IS NULL OR se.subgroup IS NULL OR se.subgroup = %s)
           GROUP BY se.id, lt.start_time, lt.end_time, s.name, ty.code, ty.name
           ORDER BY se.lesson_number, COALESCE(se.subgroup, 0), se.id""",
        (
            group_id,
            week["semester_id"],
            target.isoweekday(),
            week["week_number"],
            week["week_number"],
            week["week_type"],
            subgroup,
            subgroup,
        ),
    ).fetchall()
    return week, rows


@router.get("/api/v1/schedule")
def schedule(
    group_id: int = Query(ge=1),
    date_from: date = Query(...),
    date_to: date = Query(...),
    subgroup: Optional[int] = Query(default=None, ge=1, le=2),
):
    if date_to < date_from:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_date_range", "message": "Дата окончания раньше даты начала."},
        )
    if (date_to - date_from).days > 13:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "date_range_too_large",
                "message": "За один запрос можно получить не более 14 дней.",
            },
        )
    try:
        with connection() as conn:
            group = conn.execute(
                """SELECT g.id, g.name, g.course, p.code AS direction_code,
                          COALESCE(p.name, p.code) AS direction_name
                   FROM student_groups g JOIN programs p ON p.id = g.program_id WHERE g.id = %s""",
                (group_id,),
            ).fetchone()
            if group is None:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "group_not_found", "message": "Группа не найдена."},
                )
            days = []
            current = date_from
            while current <= date_to:
                week, rows = lessons_for_date(conn, group_id, current, subgroup)
                days.append(
                    {
                        "date": current.isoformat(),
                        "academic_week": week["week_number"] if week else None,
                        "week_type": week["week_type"] if week else None,
                        "lessons": [dict(row) for row in rows],
                    }
                )
                current += timedelta(days=1)
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {
        "group": group,
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "days": days,
    }


@router.get("/api/v1/rooms")
def rooms(query: str = Query(min_length=1, max_length=40)):
    search = "%" + query.strip() + "%"
    try:
        with connection() as conn:
            rows = conn.execute(
                """SELECT c.id, c.code, c.room_number, c.floor_id, b.name AS building, f.number AS floor,
                          c.map_x, c.map_y, f.plan_path
                   FROM classrooms c LEFT JOIN floors f ON f.id = c.floor_id
                   LEFT JOIN buildings b ON b.id = f.building_id
                   WHERE c.code ILIKE %s OR c.room_number ILIKE %s
                   ORDER BY b.name, f.number, c.code LIMIT 50""",
                (search, search),
            ).fetchall()
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {"items": rows}


@router.get("/api/v1/floors")
def floors():
    try:
        with connection() as conn:
            rows = conn.execute(
                """SELECT f.id, f.number, b.name AS building, f.plan_path,
                          COUNT(c.id) AS room_count
                   FROM floors f JOIN buildings b ON b.id = f.building_id
                   LEFT JOIN classrooms c ON c.floor_id = f.id
                   GROUP BY f.id, b.name ORDER BY b.name, f.number"""
            ).fetchall()
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {"items": rows}


@router.get("/api/v1/floors/{floor_id}/map")
def floor_map(floor_id: int):
    try:
        with connection() as conn:
            floor = conn.execute(
                """SELECT f.id, f.number, f.plan_path, f.plan_width, f.plan_height,
                          b.id AS building_id, b.name AS building, b.address
                   FROM floors f JOIN buildings b ON b.id = f.building_id WHERE f.id = %s""",
                (floor_id,),
            ).fetchone()
            if floor is None:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "floor_not_found", "message": "Этаж не найден."},
                )
            rooms = conn.execute(
                """SELECT id, code, room_number, map_x, map_y FROM classrooms
                   WHERE floor_id = %s ORDER BY code""",
                (floor_id,),
            ).fetchall()
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {"floor": floor, "rooms": rooms}


@router.get("/api/v1/miniapp")
def miniapp_configuration():
    try:
        with connection() as conn:
            groups = conn.execute(
                """SELECT g.id, g.name, g.course, p.code AS direction_code,
                          ARRAY(SELECT DISTINCT se.subgroup
                                FROM schedule_entries se
                                WHERE se.group_id = g.id AND se.is_active
                                  AND se.subgroup BETWEEN 1 AND 2
                                ORDER BY se.subgroup) AS subgroups
                   FROM student_groups g JOIN programs p ON p.id = g.program_id
                   WHERE g.course BETWEEN 1 AND 5 AND p.education_level <> 'магистратура'
                   ORDER BY g.course, p.code, g.name"""
            ).fetchall()
            weeks = conn.execute(
                """SELECT week_number, date_from, date_to, week_type
                   FROM academic_weeks ORDER BY date_from, week_number"""
            ).fetchall()
    except (PsycopgError, DatabaseNotConfigured) as error:
        raise database_error(error) from None
    return {"groups": groups, "weeks": weeks}
