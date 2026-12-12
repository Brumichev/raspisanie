import inspect
import os
import unittest
from datetime import date
from typing import Annotated
from unittest.mock import MagicMock, patch

import psycopg
from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError
from src.api import routes
from src.infrastructure import database
from src.infrastructure.database import DatabaseNotConfigured


class PublicRoutesTests(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.mock_db = patch.object(routes, "connection")
        self.db = self.mock_db.start()
        self.addCleanup(self.mock_db.stop)
        self.db.return_value.__enter__.return_value = self.conn
        self.cursor = self.conn.execute.return_value

    def get_schedule(self, **params):
        return routes.schedule(
            **{
                "group_id": 1,
                "date_from": date(2026, 9, 1),
                "date_to": date(2026, 9, 1),
                "subgroup": None,
                **params,
            }
        )

    def assert_http_error(self, status, func, *args, **kwargs):
        with self.assertRaises(HTTPException) as error:
            func(*args, **kwargs)
        self.assertEqual(error.exception.status_code, status)

    def assert_invalid_parameter(self, func, name, value):
        parameter = inspect.signature(func).parameters[name]
        adapter = TypeAdapter(Annotated[parameter.annotation, parameter.default])
        with self.assertRaises(ValidationError):
            adapter.validate_python(value)

    def test_courses_including_fifth(self):
        self.cursor.fetchall.return_value = [{"course": 1}, {"course": 5}]
        self.assertEqual(routes.courses(), {"items": [{"course": 1}, {"course": 5}]})

    def test_invalid_course_rejected(self):
        for course in (0, 6):
            with self.subTest(course=course):
                self.assert_invalid_parameter(routes.directions, "course", course)

    def test_group_filter_uses_parameters(self):
        self.cursor.fetchall.return_value = [{"id": 7, "name": "CI-5"}]
        self.assertEqual(routes.groups(5, 2)["items"][0]["id"], 7)
        self.assertEqual(self.conn.execute.call_args.args[1], [5, 2])

    def test_reversed_dates_rejected(self):
        self.assert_http_error(422, self.get_schedule, date_to=date(2026, 8, 31))
        self.db.assert_not_called()

    def test_fifteen_day_range_rejected(self):
        self.assert_http_error(422, self.get_schedule, date_to=date(2026, 9, 15))
        self.db.assert_not_called()

    def test_fourteen_day_range_allowed(self):
        self.cursor.fetchone.return_value = {"id": 1}
        with patch.object(routes, "lessons_for_date", return_value=(None, [])) as lessons:
            response = self.get_schedule(date_to=date(2026, 9, 14))
        self.assertEqual(len(response["days"]), 14)
        self.assertEqual(lessons.call_count, 14)

    def test_invalid_subgroup_rejected(self):
        self.assert_invalid_parameter(routes.schedule, "subgroup", 3)

    def test_unknown_group_returns_404(self):
        self.cursor.fetchone.return_value = None
        self.assert_http_error(404, self.get_schedule)

    def test_empty_day_returns_success(self):
        self.cursor.fetchone.return_value = {"id": 1}
        with patch.object(routes, "lessons_for_date", return_value=(None, [])):
            response = self.get_schedule()
        self.assertEqual(
            response["days"],
            [{"date": "2026-09-01", "academic_week": None, "week_type": None, "lessons": []}],
        )

    def test_lesson_query_passes_calendar_and_subgroup(self):
        week = {"semester_id": 2, "week_number": 7, "week_type": "numerator"}
        self.cursor.fetchone.return_value = week
        self.cursor.fetchall.return_value = [{"id": 10}]
        self.assertEqual(
            routes.lessons_for_date(self.conn, 3, date(2026, 9, 1), 2), (week, [{"id": 10}])
        )
        self.assertEqual(self.conn.execute.call_args.args[1], (3, 2, 2, 7, 7, "numerator", 2, 2))

    def test_outside_academic_week_does_not_query_lessons(self):
        self.cursor.fetchone.return_value = None
        self.assertEqual(routes.lessons_for_date(self.conn, 1, date(2026, 9, 1), None), (None, []))
        self.conn.execute.assert_called_once()

    def test_room_search_uses_bound_parameters(self):
        self.cursor.fetchall.return_value = []
        query = "' OR 1=1 --"
        self.assertEqual(routes.rooms(query), {"items": []})
        sql, params = self.conn.execute.call_args.args
        self.assertNotIn(query, sql)
        self.assertEqual(params, ("%" + query + "%",) * 2)

    def test_empty_room_search_rejected(self):
        self.assert_invalid_parameter(routes.rooms, "query", "")

    def test_unknown_floor_returns_404(self):
        self.cursor.fetchone.return_value = None
        self.assert_http_error(404, routes.floor_map, 999)

    def test_floor_without_plan_returns_available_data(self):
        self.cursor.fetchone.return_value = {"id": 2, "plan_path": None}
        self.cursor.fetchall.return_value = [{"id": 1, "code": "209"}]
        response = routes.floor_map(2)
        self.assertIsNone(response["floor"]["plan_path"])
        self.assertEqual(response["rooms"][0]["code"], "209")

    def test_database_unavailable_returns_503(self):
        self.db.side_effect = DatabaseNotConfigured("private configuration")
        with self.assertRaises(HTTPException) as error:
            routes.health()
        self.assertEqual(error.exception.status_code, 503)
        self.assertNotIn("private configuration", str(error.exception.detail))

    def test_directions_use_course_filter(self):
        self.cursor.fetchall.return_value = [{"id": 4, "code": "CI"}]
        self.assertEqual(routes.directions(5), {"items": [{"id": 4, "code": "CI"}]})
        self.assertEqual(self.conn.execute.call_args.args[1], (5,))

    def test_floors_return_available_floors(self):
        self.cursor.fetchall.return_value = [{"id": 1, "number": 1, "room_count": 10}]
        self.assertEqual(routes.floors(), {"items": [{"id": 1, "number": 1, "room_count": 10}]})

    def test_miniapp_returns_groups_and_weeks(self):
        groups = [{"id": 1, "name": "CI-5", "course": 5}]
        weeks = [{"week_number": 1, "week_type": "числитель"}]
        self.cursor.fetchall.side_effect = [groups, weeks]
        self.assertEqual(routes.miniapp_configuration(), {"groups": groups, "weeks": weeks})

    def test_unexpected_database_error_hides_details(self):
        error = routes.database_error(psycopg.DataError("private data"))
        self.assertEqual(error.status_code, 500)
        self.assertNotIn("private data", str(error.detail))


class DatabaseConnectionTests(unittest.TestCase):
    def test_missing_database_url(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            with self.assertRaises(DatabaseNotConfigured), database.connection():
                self.fail("Соединение не должно быть открыто")

    def test_direct_connection_closed_after_error(self):
        with (
            patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/local"}),
            patch.object(database, "_pool", None),
            patch.object(database.psycopg, "connect") as connect,
        ):
            with self.assertRaises(ValueError), database.connection():
                raise ValueError("Ошибка запроса")
            connect.return_value.close.assert_called_once()

    def test_invalid_database_url(self):
        with (
            patch.dict(os.environ, {"DATABASE_URL": "invalid"}),
            patch.object(database, "_pool", None),
            patch.object(database.psycopg, "connect", side_effect=psycopg.ProgrammingError),
        ):
            with self.assertRaises(DatabaseNotConfigured), database.connection():
                self.fail("Некорректный URL принят")

    def test_pool_reused_and_closed(self):
        with (
            patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/local"}),
            patch.object(database, "ConnectionPool") as factory,
            patch.object(database.psycopg, "connect") as connect,
        ):
            pool = factory.return_value
            expected = pool.connection.return_value.__enter__.return_value
            with database.database_pool():
                with database.connection() as conn:
                    self.assertIs(conn, expected)
                with database.connection() as conn:
                    self.assertIs(conn, expected)
                self.assertEqual(pool.connection.call_count, 2)
                connect.assert_not_called()
            pool.open.assert_called_once()
            pool.close.assert_called_once()
            self.assertIsNone(database._pool)
