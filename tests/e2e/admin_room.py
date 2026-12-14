"""Проверка редактора на отдельном контуре с группой CI-5 и кабинетами CI-A, CI-B."""

import os
from urllib.request import urlopen
import json

from playwright.sync_api import expect, sync_playwright


def main():
    url = os.environ["ADMIN_TEST_URL"].rstrip("/")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        student = browser.new_page()
        student.clock.set_fixed_time("2026-09-01T12:00:00Z")
        student.route("https://telegram.org/**", lambda route: route.abort())
        student.goto(os.environ.get("STUDENT_TEST_URL", "http://localhost:8000"))
        # Карта доступна до выбора учебной группы.
        student.locator('[data-tab="map"]').click()
        floor_map = student.frame_locator("#buildingMap")
        expect(floor_map.locator("#floors button")).to_have_count(5)
        for floor in range(1, 6):
            floor_map.get_by_role("button", name=f"{floor} этаж", exact=True).click()
            expect(floor_map.locator("#map")).to_have_attribute(
                "aria-label", f"План корпуса № 2, {floor} этаж"
            )
        student.locator('[data-tab="schedule"]').click()
        student.locator("#chooseGroup").click()
        student.get_by_label("Поиск группы").fill("ci5")
        student.get_by_role("button", name="CI-5 · 5 курс").click()
        expect(student.get_by_role("combobox", name="Курс", exact=True)).to_have_value("5")
        expect(student.get_by_role("combobox", name="Направление", exact=True)).to_have_value("CI")
        student.get_by_role("button", name="Сохранить", exact=True).click()
        expect(student.locator(".lesson-entry .room-links")).to_contain_text("CI-A")

        # Проверка учебного расписания и сохранения выбора группы.
        student.locator("#weekMode").click()
        expect(student.locator("#weekMode")).to_have_attribute("aria-pressed", "true")
        expect(student.locator(".lesson-entry .room-links")).to_contain_text("CI-A")
        student.locator("#dayMode").click()
        expect(student.locator("#dayMode")).to_have_attribute("aria-pressed", "true")
        student.reload()
        expect(student.locator("#studyGroup")).to_contain_text("CI-5")
        expect(student.locator(".lesson-entry .room-links")).to_contain_text("CI-A")

        # Поиск существующего помещения и переход к его отметке на карте.
        student.locator('[data-tab="map"]').click()
        student.locator("#roomSearch").fill("402-2")
        student.locator("#roomResults .place").filter(has_text="402-2").click()
        expect(student.frame_locator("#buildingMap").locator(".room.active")).to_contain_text("402")
        student.locator("#roomSearch").fill("несуществующийкабинет")
        expect(student.locator("#roomResults")).to_contain_text("Совпадений пока нет")
        student.locator('[data-tab="schedule"]').click()

        page = browser.new_page()
        page.goto(url)
        page.get_by_label("Ключ администратора").fill(os.environ["ADMIN_TOKEN"])
        page.get_by_role("button", name="Войти").click()
        page.locator("#group").select_option(label="CI-5")
        page.locator("#date").fill("2026-09-01")
        page.get_by_role("button", name="Показать пары").click()
        page.locator("#lesson").select_option("1")
        page.locator("#lessonFields_room_ids").select_option(label="CI-B")
        page.get_by_role("button", name="Изменить только кабинет").click()
        expect(page.get_by_role("status")).to_contain_text("Кабинет изменён")
        with urlopen(
            url + "/api/v1/schedule?group_id=1&date_from=2026-09-01&date_to=2026-09-01"
        ) as response:
            lesson = json.load(response)["days"][0]["lessons"][0]
        assert lesson["classrooms"] == "CI-B" and lesson["room_ids"] == [2]
        student.reload()
        expect(student.locator(".lesson-entry .room-links")).to_contain_text("CI-B")
        # Другая группа: карточка занятия с кабинетом на реальной карте.
        student.locator('[data-tab="profile"]').click()
        student.get_by_label("Поиск группы").fill("ci5b")
        student.get_by_role("button", name="CI-5B · 5 курс", exact=True).click()
        student.get_by_role("button", name="Сохранить", exact=True).click()
        expect(student.locator("#studyGroup")).to_contain_text("CI-5B")
        expect(student.locator(".lesson-entry .room-links")).to_contain_text("402-2")
        student.reload()
        expect(student.locator("#studyGroup")).to_contain_text("CI-5B")

        # Выбор другой даты, отсутствие занятий и возврат к учебному дню.
        student.get_by_role("button", name="Ср, 2 сентября", exact=True).click()
        expect(student.locator("#date")).to_have_text("2 сентября")
        expect(student.locator("#lessons")).to_contain_text("Пар нет")
        student.get_by_role("button", name="Вт, 1 сентября", exact=True).click()
        expect(student.locator("#lessons .lesson")).to_contain_text("Тестовая дисциплина")

        # Поля карточки и прямой переход к кабинету из неё.
        student.locator("#lessons .lesson").click()
        expect(student.locator("dialog")).to_be_visible()
        expect(student.locator("#detailTitle")).to_have_text("Тестовая дисциплина")
        expect(student.locator("#detailTime")).to_contain_text("08:30 - 10:00")
        expect(student.locator("#detailBody")).to_contain_text("Тестовый преподаватель")
        expect(student.locator("#detailRooms")).to_contain_text("402-2")
        student.locator('#detailRooms [data-room="402-2"]').click()
        expect(student.locator("dialog")).not_to_be_visible()
        expect(student.locator("#map")).to_be_visible()
        expect(floor_map.locator(".room.active")).to_contain_text("402")
        browser.close()


if __name__ == "__main__":
    main()
