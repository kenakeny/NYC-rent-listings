"""Application factory. Run with `uvicorn app.main:app --reload`."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import config
from app.routes import api, pages


def create_app() -> FastAPI:
    app = FastAPI(title=config.APP_NAME, version="1.0.0")
    app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
    app.include_router(api.router)
    app.include_router(pages.router)
    return app


app = create_app()
