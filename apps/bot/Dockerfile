FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY apps/bot /app/apps/bot
RUN pip install --no-cache-dir /app/apps/bot

CMD ["python", "/app/apps/bot/src/main.py"]
