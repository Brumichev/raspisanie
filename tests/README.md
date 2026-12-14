# Проверки

## Модульные тесты

Из корня репозитория в Bash:

```sh
python -m pip install ./apps/backend ./apps/bot coverage==7.10.7
PYTHONPATH=apps/backend:apps/backend/tests python -m unittest -v test_admin_extended test_public_routes test_bot
```

56 модульных тестов (версия 01adb09) выполняются без запущенного приложения.

## Интеграционный тест

Установите TEST_DATABASE_URL с адресом отдельной тестовой PostgreSQL и выполните:

```sh
PYTHONPATH=apps/backend python -m unittest discover -s apps/backend/tests -p test_admin_integration.py -v
```

Тест создаёт и удаляет собственную временную схему. Не используйте рабочую БД.

## Сквозная проверка

Сценарий `e2e/admin_room.py` проверяет выбор группы, сохранение профиля, расписание на день и неделю, поиск существующего и отсутствующего кабинета, смену кабинета администратором и отображение изменений у студента. Дополнительно проверяются карта без группы, все пять этажей, смена группы, выбор даты, поля карточки занятия и переход из неё на карту. Требуется заранее запущенный отдельный стенд с группами CI-5 и CI-5B и кабинетами CI-A, CI-B и 402-2; подготовка данных описана в `.github/workflows/ci.yml`. Перед каждым прогоном восстановите исходные данные.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/e2e/admin_room.py
```

Задайте ADMIN_TEST_URL, STUDENT_TEST_URL и ADMIN_TOKEN тестового стенда.

## Проверка производительности

```sh
python tests/performance.py --base-url http://localhost:8000 --group-id 1 --date 2026-09-01 --room CI-A
```

Только на тестовом стенде. По умолчанию 100 запросов на каждый из трёх уровней нагрузки (10, 25, 50) для каждого из двух сценариев; предел API 250 мс. Результат не является измерением полной задержки интерфейса.

## Покрытие Python-кода

```sh
PYTHONPATH=apps/backend:apps/backend/tests python -m coverage run --source=apps/backend/src,apps/bot/src -m unittest -v test_admin_extended test_public_routes test_bot
python -m coverage report -m
PYTHONPATH=apps/backend python -m coverage run --append --source=apps/backend/src,apps/bot/src -m unittest discover -s apps/backend/tests -p test_admin_integration.py -v
python -m coverage report -m
```

Для версии 01adb09 модульное покрытие составляет 81 %, совокупное — 87 %. Измерение не охватывает JavaScript и реальную интеграцию Telegram. [Результаты CI](https://github.com/Brumichev/raspisanie/actions/runs/49017519906).

## Результаты Staging

Версия 01adb09, 12.12.2026: 600 запросов, 0 ошибок и превышений порога 250 мс. Измеряется задержка API, а не полная задержка интерфейса.

| Сценарий | Параллельных запросов | p95, мс |
| --- | ---: | ---: |
| Расписание | 10 | 49,68 |
| Расписание | 25 | 91,50 |
| Расписание | 50 | 160,76 |
| Поиск кабинета | 10 | 45,45 |
| Поиск кабинета | 25 | 97,12 |
| Поиск кабинета | 50 | 121,37 |

Сквозная проверка профиля, расписания, поиска кабинета и изменения занятия пройдена. Проверка запроса без авторизации (401) и конфликта (409) пройдена. [Запуск Staging и Production](https://github.com/Brumichev/raspisanie/actions/runs/49017519910).
