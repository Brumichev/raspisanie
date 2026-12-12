# Сервер приложения

Реализован API чтения для Mini App и защищённый административный API. Сервер предоставляет курсы, направления, группы, расписание на период, поиск кабинетов и данные этажей. Правила учебных недель берутся из `academic_weeks`, а не из номера недели ISO.

## Подготовка базы

1. Скопируйте `.env.example` в `.env`, задайте `POSTGRES_PASSWORD` и `DATABASE_URL`.
2. Загрузите переменные из `.env` в текущий терминал: `set -a; . ./.env; set +a`.
3. Запустите отдельный контейнер БД командой `docker compose -f infra/compose.yaml up -d --wait database`.
4. Установите сервер командой `python -m pip install -e apps/backend`.
5. Примените схему командой `python apps/backend/scripts/apply_migrations.py`.
6. Для первичного импорта используйте `python apps/backend/scripts/import_sqlite.py --source /путь/к/schedule_ready.db --only-if-empty`.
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

Чтение открыто. Административные маршруты `/api/admin/*` требуют ключ `ADMIN_TOKEN` в заголовке Authorization: Bearer. Они поддерживают создание, изменение и деактивацию занятий, управление справочниками, изменение комнат карты и журнал действий. `/api/v1/building-map` отдаёт актуальную карту корпуса № 2. Подробнее см. [панель администратора](../admin/README.md).

## Mini App

FastAPI отдаёт интерфейс и API с одного адреса. Браузер загружает `/api/v1/...` с того же домена, с которого открыта страница. При отдельном размещении интерфейса задайте `window.IITE_API_BASE_URL` до загрузки `src/app.js` и укажите домен интерфейса в `WEB_ORIGINS` на сервере.

## Быстрый запуск на Windows без VPS

Для временного теста используй Python 3.12, запущенный Docker Desktop и локальный `schedule_ready.db`. Для теста в Telegram также нужны `cloudflared` и токен бота. Если `.env` ещё нет, создай его из `.env.example`. Укажи путь к SQLite в `SCHEDULE_SQLITE_PATH` или скопируй файл в `database/data/schedule_ready.db`. Если том PostgreSQL уже существует, используй прежний пароль.

В PowerShell из корня репозитория сначала запусти локальную проверку.

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\infra\run-local-test.ps1 -LocalOnly
```

Открой `http://127.0.0.1:8000`, выбери группу и проверь расписание. SQLite открывается только для чтения, а первичный импорт выполняется только в пустые таблицы PostgreSQL. Для теста в Telegram останови локальный режим через Ctrl+C и запусти `.\infra\run-local-test.ps1`. Вставь новый `trycloudflare.com` URL из окна туннеля. Скрипт проверит публичный API, после чего попросит ввести токен бота в скрытое поле. В Telegram отправь `/start` и нажми новую кнопку. PostgreSQL остаётся запущенным после завершения скрипта.

Если возникла ошибка, проверь `http://127.0.0.1:8000/health` и `/api/v1/courses`. Ответ 503 с кодом `database_unavailable` указывает на подключение к PostgreSQL или схему. Ответ 200 с пустым списком курсов указывает на отсутствие импорта. Если локальный API работает, а тот же запрос через HTTPS падает, проверь `cloudflared.log` и повтори проверку без VPN. Для ошибок API смотри `backend.log` и `backend-access.log`.

Временный адрес прекращает работу после остановки туннеля, а новый запуск выдаёт новый URL. Ссылку смогут открыть люди, которым она известна; не публикуй её. Для постоянного размещения понадобится отдельный хостинг.

## Размещение в Railway

Пошаговая настройка сервисов PostgreSQL, API и бота находится в [инструкции Railway](../../infra/RAILWAY.md). В Railway Mini App отдаётся самим API с того же HTTPS-домена, а схема базы применяется при старте API.
