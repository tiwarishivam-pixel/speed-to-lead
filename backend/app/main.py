from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import api, webhooks
from .seed import seed_if_empty

app = FastAPI(title="SmileCare Speed-to-Lead", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(webhooks.router)
app.include_router(api.router)


@app.on_event("startup")
def on_startup() -> None:
    seed_if_empty()


@app.get("/")
def root():
    return {"ok": True, "docs": "/docs", "health": "/api/health"}
