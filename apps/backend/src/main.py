import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.api.admin import router as admin_router, public_map_router
from src.api.routes import router

app = FastAPI(title="Расписание ИИТЭ API", version="0.1.0")
origins = [
    item.strip()
    for item in os.environ.get("WEB_ORIGINS", "http://localhost:8080").split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)
app.include_router(router)
app.include_router(admin_router)
app.include_router(public_map_router)

# Временный локальный запуск отдаёт Mini App и API с одного origin,
# чтобы Telegram открывал приложение через один Quick Tunnel.
miniapp_directory = Path(__file__).resolve().parents[2] / "miniapp"
if miniapp_directory.is_dir():
    app.mount("/", StaticFiles(directory=str(miniapp_directory), html=True), name="miniapp")
