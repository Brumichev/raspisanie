# Модель данных

Рабочая база данных PostgreSQL хранит учебные справочники, календарь, повторяющиеся занятия, правки карты корпуса № 2 и журнал административных операций. Исходная SQLite используется только для первичного импорта.

| Таблица | Основные поля |
| --- | --- |
| programs | id, code, name, education_level |
| student_groups | id, name, course, program_id, source_page |
| subjects | id, name |
| teachers | id, full_name |
| buildings, floors | корпус, этаж, путь и размеры плана |
| classrooms | id, code, room_number, floor_id, map_x, map_y |
| lesson_types | id, code, name |
| lesson_times | lesson_number, start_time, end_time |
| semesters | id, academic_year, semester_name, date_from, date_to |
| academic_weeks | semester_id, week_number, date_from, date_to, week_type |
| schedule_entries | id, semester_id, group_id, subject_id, lesson_type_id, classroom_id, day_of_week, lesson_number, subgroup, week_from, week_to, week_parity, notes, raw_text, source_page, is_active |
| schedule_teachers | schedule_entry_id, teacher_id |
| schedule_classrooms | schedule_entry_id, classroom_id |
| admin_map_items | item_id, data (JSONB: code, title, note, x, y) |
| admin_audit | id, created_at, action, entity, record_id |

## Ограничения

Внешние ключи связывают справочники и занятия. Подгруппа задаётся значением 1, 2 или NULL (вся группа). Код кабинета уникален. При создании и изменении проверяются существование учебных недель, пересечение диапазонов, тип недели, группа, подгруппа, преподаватели и кабинеты. Удаление занятия меняет is_active на false. Используемые справочные записи нельзя физически удалить, если существуют зависимые ссылки.

Правки существующих помещений хранятся отдельно от статического SVG-плана. При GET /api/v1/building-map сервер накладывает сохранённые значения на исходную карту. Структура здания и геометрия этажей не изменяются через панель. Журнал содержит время, операцию, тип и идентификатор объекта, но не персональные аккаунты администраторов и не полные снимки данных.

Изменение отдельной даты, дополнительные занятия вне существующего календаря и автоматический импорт PDF через панель относятся к будущим расширениям.

## Время пар

| Пара | Начало | Конец |
| --- | --- | --- |
| 1 | 08:30 | 10:00 |
| 2 | 10:20 | 11:50 |
| 3 | 12:10 | 13:40 |
| 4 | 14:00 | 15:30 |
| 5 | 15:50 | 17:20 |
| 6 | 17:40 | 19:10 |
| 7 | 19:30 | 21:00 |
