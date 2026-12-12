"""Integration smoke test. Set TEST_DATABASE_URL to a disposable PostgreSQL database."""

import os
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from fastapi import HTTPException
from src.api.admin import (
    create_lesson,
    get_lesson,
    update_lesson,
    delete_lesson,
    add_catalog,
    delete_catalog,
    edit_map,
    building_map,
    audit_log,
)
from src.api.admin_service import Lesson, MapRoom
from src.api.routes import schedule
from datetime import date


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "TEST_DATABASE_URL not set")
class AdminIntegration(unittest.TestCase):
    def test_crud_map_and_conflict(self):
        url = os.environ["TEST_DATABASE_URL"]
        schema = "admin_test_" + uuid.uuid4().hex
        with psycopg.connect(url, autocommit=True) as owner:
            owner.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                test_url = make_conninfo(url, options="-c search_path=" + schema)
                with psycopg.connect(test_url) as conn:
                    root = Path(__file__).resolve().parents[3]
                    for migration in sorted((root / "database" / "migrations").glob("*.sql")):
                        conn.execute(migration.read_text(encoding="utf-8"))
                    conn.execute("""INSERT INTO semesters (academic_year,semester_name,date_from,date_to) VALUES ('2026','Осень','2026-09-01','2026-12-31');
                    INSERT INTO academic_weeks (semester_id,week_number,date_from,date_to,week_type) VALUES (1,1,'2026-09-07','2026-09-13','числитель');
                    INSERT INTO programs (code,name,education_level) VALUES ('TEST','Тест','бакалавриат');
                    INSERT INTO student_groups (name,course,program_id) VALUES ('TEST-1',1,1);
                    INSERT INTO subjects (name) VALUES ('Тест');
                    INSERT INTO lesson_times VALUES (1,'08:30','10:00'),(2,'10:20','11:50');
                    INSERT INTO teachers (full_name) VALUES ('Тестовый преподаватель');
                    INSERT INTO classrooms (code) VALUES ('999-2');""")
                with patch.dict(os.environ, {"DATABASE_URL": test_url}):
                    data = Lesson(
                        semester_id=1,
                        group_id=1,
                        subject_id=1,
                        day_of_week=1,
                        lesson_number=1,
                        teacher_ids=[1],
                        room_ids=[1],
                    )
                    ident = create_lesson(data)["id"]
                    self.assertEqual(get_lesson(ident)["room_ids"], [1])
                    with self.assertRaises(HTTPException) as error:
                        create_lesson(data)
                    self.assertEqual(error.exception.status_code, 409)
                    update_lesson(ident, data.model_copy(update={"lesson_number": 2}))
                    d = date(2026, 9, 7)
                    self.assertEqual(
                        schedule(1, d, d, None)["days"][0]["lessons"][0]["lesson_number"], 2
                    )
                    subject = add_catalog("subjects", {"name": "Новая дисциплина"})["id"]
                    delete_catalog("subjects", subject)
                    edit_map("1:102", MapRoom(code="102", title="Тест", x=81, y=590))
                    self.assertTrue(
                        any(i.get("title") == "Тест" for i in building_map()["floors"][0]["items"])
                    )
                    delete_lesson(ident)
                    self.assertEqual(schedule(1, d, d, None)["days"][0]["lessons"], [])
                    self.assertGreaterEqual(len(audit_log()["items"]), 6)
            finally:
                owner.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
