from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import api, webhooks
from .seed import prepare_db

LOCAL_ORIGINS = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:3001",
    "http://localhost:3001",
    "http://127.0.0.1:3002",
    "http://localhost:3002",
]

app = FastAPI(title="SmileCare Speed-to-Lead", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=LOCAL_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(webhooks.router)
app.include_router(api.router)


@app.on_event("startup")
def on_startup() -> None:
    prepare_db()


@app.get("/")
def root():
    return {"ok": True, "docs": "/docs", "health": "/api/health"}
