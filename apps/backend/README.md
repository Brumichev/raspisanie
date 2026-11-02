# Сервер приложения

Реализован read-only API для Mini App. Сервер предоставляет курсы, направления, группы, расписание на период, поиск кабинетов и данные этажей. Правила учебных недель берутся из `academic_weeks`, а не из номера недели ISO.

## Подготовка базы

1. Скопируйте `.env.example` в `.env`, задайте `POSTGRES_PASSWORD` и `DATABASE_URL`.
2. Загрузите переменные из `.env` в текущий терминал: `set -a; . ./.env; set +a`.
3. Запустите отдельный контейнер БД: `docker compose -f infra/compose.yaml up -d database`.
4. Создайте таблицы: `docker compose -f infra/compose.yaml exec -T database psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f - < database/migrations/001_initial.sql`.
5. Установите сервер: `python -m pip install -e apps/backend`.
6. Перенесите имеющуюся базу расписания: `python apps/backend/scripts/import_sqlite.py --source /путь/к/schedule_ready.db`.
7. Запустите API: `uvicorn src.main:app --app-dir apps/backend --reload --host 0.0.0.0 --port 8000`.

`DATABASE_URL` укажите в формате `postgresql://пользователь:пароль@localhost:5432/база` и подставьте те же значения, что в `.env`. Исходный SQLite-файл не хранится в Git. Скрипт импорта переносит группы 1–5 курсов, включая специалитет, расписание, учебные недели, преподавателей и кабинеты. Программы магистратуры исключаются.

## Интерфейс API

- `GET /health`
- `GET /api/v1/courses`
- `GET /api/v1/directions?course=1`
- `GET /api/v1/groups?course=1&direction_id=1`
- `GET /api/v1/schedule?group_id=1&date_from=2026-11-02&date_to=2026-11-08`
- `GET /api/v1/rooms?query=204`
- `GET /api/v1/floors`
- `GET /api/v1/floors/{id}/map`

Чтение открыто. Изменяющие административные маршруты пока не реализованы. Планы этажей и координаты кабинетов импортируются, если они заполнены в исходной базе.

## Mini App

Интерфейс обращается к `http://localhost:8000`. Для размещённого приложения задайте `window.IITE_API_BASE_URL` до загрузки `src/app.js` и добавьте адрес сайта в `WEB_ORIGINS`.

## Быстрый запуск на Windows без VPS

Для временного теста используй скрипт `infra/run-local-test.ps1`. Нужны Python, Docker Desktop, `cloudflared` и локальный `schedule_ready.db`. Скопируй `.env.example` в `.env`, задай пароль PostgreSQL и скопируй базу в `database/data/schedule_ready.db`. Затем открой PowerShell в корне репозитория и выполни:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\infra\run-local-test.ps1
```

Скрипт установит зависимости, поднимет PostgreSQL, импортирует расписание, запустит API и Mini App на одном адресе. В отдельном окне появится временный `trycloudflare.com` URL. Вставь его в PowerShell по запросу, затем введи новый токен BotFather в скрытое поле. Открой бота в Telegram и отправь `/start`. Окна API и Cloudflare Tunnel оставь открытыми до конца теста.

Временный адрес прекращает работу после остановки туннеля, а новый запуск выдаёт новый URL. Ссылку смогут открыть люди, которым она известна; не публикуй её. Для постоянного размещения понадобится отдельный хостинг.

## Размещение в Railway

Пошаговая настройка сервисов PostgreSQL, API и бота находится в [инструкции Railway](../../infra/RAILWAY.md). В Railway Mini App отдаётся самим API с того же HTTPS-домена, а схема базы применяется при старте API.
