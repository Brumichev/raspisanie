import asyncio
import os
import unittest
from unittest.mock import patch, MagicMock
import psycopg
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from src.api import admin, admin_service
from src.api.admin import require_admin, router
from src import main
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


class AdminRouteTests(unittest.TestCase):
    def setUp(self):
        context = patch.object(admin, "db")
        self.db = context.start()
        self.addCleanup(context.stop)
        self.conn = self.db.return_value.__enter__.return_value
        self.cursor = self.conn.execute.return_value
        self.change = admin.RoomChange(room_id=2, expected_rooms=[1])

    def assert_status(self, status, operation, *args):
        with self.assertRaises(HTTPException) as error:
            operation(*args)
        self.assertEqual(error.exception.status_code, status)

    def test_admin_disabled(self):
        with patch.dict(os.environ, {"ADMIN_TOKEN": ""}):
            self.assert_status(503, require_admin, None)

    def test_room_change_success(self):
        self.cursor.fetchone.side_effect = [{"classroom_id": 1}, {"code": "202"}, None]
        self.cursor.fetchall.return_value = []
        self.assertEqual(admin.change_room(5, self.change), {"room": "202"})
        self.db.assert_called_once_with(write=True)
        self.assertEqual(self.conn.execute.call_count, 8)

    def test_room_change_missing_lesson(self):
        self.cursor.fetchone.return_value = None
        self.assert_status(404, admin.change_room, 5, self.change)

    def test_room_change_stale_selection(self):
        self.cursor.fetchone.return_value = {"classroom_id": 3}
        self.cursor.fetchall.return_value = []
        self.assert_status(409, admin.change_room, 5, self.change)

    def test_room_change_missing_room(self):
        self.cursor.fetchone.side_effect = [{"classroom_id": 1}, None]
        self.cursor.fetchall.return_value = []
        self.assert_status(404, admin.change_room, 5, self.change)

    def test_room_change_conflict(self):
        self.cursor.fetchone.side_effect = [{"classroom_id": 1}, {"code": "202"}, {"id": 8}]
        self.cursor.fetchall.return_value = []
        self.assert_status(409, admin.change_room, 5, self.change)
        self.assertEqual(self.conn.execute.call_count, 4)

    def test_catalog_update(self):
        self.cursor.fetchone.return_value = {"id": 3}
        self.assertEqual(admin.update_catalog("subjects", 3, {"name": "Физика"}), {"id": 3})
        self.assertEqual(self.conn.execute.call_args_list[0].args[1], ["Физика", 3])
        self.db.assert_called_once_with(write=True)

    def test_catalog_update_missing_record(self):
        self.cursor.fetchone.return_value = None
        self.assert_status(404, admin.update_catalog, "subjects", 3, {"name": "Физика"})

    def test_catalog_delete_missing_record(self):
        self.cursor.fetchone.return_value = None
        self.assert_status(404, admin.delete_catalog, "subjects", 3)

    def test_unknown_map_room_rejected(self):
        with patch.object(admin, "map_project", return_value={"floors": []}):
            room = MapRoom(code="1", title="Тест", x=1, y=1)
            self.assert_status(404, admin.edit_map, "missing", room)
        self.conn.execute.assert_not_called()

    def test_integrity_error_reports_conflict(self):
        with patch.object(admin_service, "connection") as connection:
            connection.return_value.__enter__.side_effect = psycopg.IntegrityError("private")
            with self.assertRaises(HTTPException) as error, admin_service.db(write=True):
                self.fail("Запись не должна быть выполнена")
            self.assertEqual(error.exception.status_code, 409)
            self.assertNotIn("private", str(error.exception.detail))

    def test_lifespan_opens_and_closes_pool(self):
        async def exercise():
            with patch.object(main, "database_pool") as pool:
                async with main.lifespan(main.app):
                    pool.return_value.__enter__.assert_called_once()
                    pool.return_value.__exit__.assert_not_called()
                pool.return_value.__exit__.assert_called_once()

        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
