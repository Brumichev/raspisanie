# Проверки

## Модульные тесты

Из корня репозитория после установки зависимостей backend:

```sh
python -m pip install -e apps/backend
python -m unittest discover -s apps/backend/tests -p test_admin_extended.py -v
```

12 проверок авторизации, валидации, конфликтов, занятий, справочников и карты выполняются без запущенного приложения.

## Интеграционный тест

Установите TEST_DATABASE_URL с адресом отдельной тестовой PostgreSQL и выполните:

```sh
python -m unittest discover -s apps/backend/tests -p test_admin_integration.py -v
```

Тест создаёт и удаляет собственную временную схему. Не используйте рабочую БД.

## Сквозная проверка

`e2e/admin_room.py` проверяет выбор группы, просмотр пары, смену кабинета администратором и отображение изменения у студента. Сценарий требует уже запущенного отдельного стенда с тестовой группой CI-5 и кабинетами CI-A и CI-B; подготовка данных описана в .github/workflows/ci.yml.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/e2e/admin_room.py
```

Перед запуском задайте ADMIN_TEST_URL, STUDENT_TEST_URL и ADMIN_TOKEN тестового стенда.

Дополнительное покрытие студенческих сценариев, нагрузочные проверки и полноценный отчёт тестирования оформляются отдельно.
