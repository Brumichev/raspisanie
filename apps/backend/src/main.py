import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes import router

app = FastAPI(title="Расписание ИИТЭ API", version="0.1.0")
origins = [item.strip() for item in os.environ.get("WEB_ORIGINS", "http://localhost:8080").split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)
app.include_router(router)
