import os
import unittest
from unittest.mock import patch, MagicMock
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from src.api.admin import require_admin, router
from src.api.admin_service import Lesson, MapRoom, save_lesson, map_project, catalog_values


class AdminTests(unittest.TestCase):
    def setUp(self):
        self.payload = dict(semester_id=1, group_id=1, subject_id=1, day_of_week=1, lesson_number=1)

    def test_authorization(self):
        with patch.dict(os.environ, {"ADMIN_TOKEN": "test-key"}):
            with self.assertRaises(HTTPException) as error:
                require_admin(None)
            self.assertEqual(error.exception.status_code, 401)
            with self.assertRaises(HTTPException):
                require_admin(HTTPAuthorizationCredentials(scheme="Bearer", credentials="bad"))
            require_admin(HTTPAuthorizationCredentials(scheme="Bearer", credentials="test-key"))

    def test_all_routes_protected(self):
        for route in router.routes:
            self.assertTrue(
                any(d.call is require_admin for d in route.dependant.dependencies), route.path
            )

    def test_invalid_lesson_rejected(self):
        for change in (
            dict(day_of_week=6),
            dict(lesson_number=8),
            dict(week_from=4, week_to=2),
            dict(subgroup=3),
            dict(week_parity="неизвестно"),
        ):
            with self.assertRaises(ValidationError):
                Lesson(**{**self.payload, **change})

    def test_create_lesson(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.side_effect = [{"ok": 1}, None, {"id": 77}]
        result = save_lesson(conn, Lesson(**self.payload, teacher_ids=[1, 1], room_ids=[2]))
        self.assertEqual(result, {"id": 77})
        statements = [str(c.args[0]) for c in conn.execute.call_args_list]
        self.assertTrue(any("admin_audit" in s for s in statements))
        self.assertTrue(any("schedule_teachers" in s and "INSERT" in s for s in statements))

    def test_update_lesson(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.side_effect = [{"ok": 1}, None, {"id": 77}]
        self.assertEqual(save_lesson(conn, Lesson(**self.payload), 77), {"id": 77})

    def test_conflict_rejected(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.side_effect = [{"ok": 1}, {"id": 99}]
        with self.assertRaises(HTTPException) as error:
            save_lesson(conn, Lesson(**self.payload))
        self.assertEqual(error.exception.status_code, 409)

    def test_no_weeks_rejected(self):
        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = None
        with self.assertRaises(HTTPException) as error:
            save_lesson(conn, Lesson(**self.payload))
        self.assertEqual(error.exception.status_code, 422)

    def test_unknown_catalog(self):
        with self.assertRaises(HTTPException) as error:
            catalog_values("not_a_table", {})
        self.assertEqual(error.exception.status_code, 404)

    def test_invalid_catalog_data(self):
        with self.assertRaises(HTTPException):
            catalog_values("subjects", {"name": ""})

    def test_valid_catalog_data(self):
        self.assertEqual(
            catalog_values("subjects", {"name": " Математика "}), (("name",), ["Математика"])
        )

    def test_map_override(self):
        conn = MagicMock()
        conn.execute.return_value.fetchall.return_value = [
            {"item_id": "1:102", "data": {"title": "Тест"}}
        ]
        data = map_project(conn)
        room = next(i for f in data["floors"] for i in f["items"] if i["id"] == "1:102")
        self.assertEqual(room["title"], "Тест")
        self.assertEqual(len(data["floors"]), 5)

    def test_invalid_map_coordinate(self):
        with self.assertRaises(ValidationError):
            MapRoom(code="102", title="Кабинет", x=-1, y=2)


if __name__ == "__main__":
    unittest.main()
