FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY apps/backend /app/apps/backend
COPY apps/miniapp /app/apps/miniapp
COPY database/migrations /app/database/migrations

RUN pip install --no-cache-dir /app/apps/backend

EXPOSE 8000
CMD ["sh", "-c", "python /app/apps/backend/scripts/apply_migrations.py && exec uvicorn src.main:app --app-dir /app/apps/backend --host 0.0.0.0 --port ${PORT:-8000}"]
