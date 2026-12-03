from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import agents, alerts, apks, auth, dashboard, devices, engines, files, schedules, tasks, templates, users
from .config import settings
from .db import session as db_session
from .services.scheduler_service import scheduler_service
from .ws import routes as ws_routes


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.storage_path()
    await db_session.init_db()
    await scheduler_service.start()
    try:
        yield
    finally:
        await scheduler_service.shutdown()
        await db_session.engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(dashboard.router)
    app.include_router(agents.router)
    app.include_router(devices.router)
    app.include_router(templates.router)
    app.include_router(tasks.router)
    app.include_router(apks.router)
    app.include_router(engines.router)
    app.include_router(schedules.router)
    app.include_router(alerts.router)
    app.include_router(files.router)
    app.include_router(ws_routes.router)

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "app": settings.app_name}

    # Serve built SPA if web/dist exists (great for single-process or cloud container)
    repo_root = Path(__file__).resolve().parents[2]
    web_dist = repo_root / "web" / "dist"
    if web_dist.exists() and (web_dist / "index.html").exists():
        assets_dir = web_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str):
            candidate = web_dist / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(web_dist / "index.html")

    return app


app = create_app()
