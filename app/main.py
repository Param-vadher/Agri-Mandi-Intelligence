"""FastAPI application entrypoint for AgriMandi Intelligence."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text

from app.bootstrap import ensure_database_initialized
from app.config import get_settings
from app.core.exceptions import AgriMandiError
from app.core.logger import configure_logging, get_logger
from app.core.middleware import SecurityHeadersMiddleware
from app.database import SessionLocal
from app.routes import admin_api, analytics_api, auth, market_api, pages, workspace_api
from app.services.scheduler_service import pipeline_scheduler

settings = get_settings()
configure_logging()
logger = get_logger("agrimandi.app")

STATIC_DIR = Path(__file__).resolve().parent / "static"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
error_templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    ensure_database_initialized()
    if settings.SCHEDULER_ENABLED and settings.APP_ENV != "test":
        pipeline_scheduler.start()
    logger.info("AgriMandi Intelligence started (env=%s, demo_mode=%s).", settings.APP_ENV, settings.DEMO_MODE)
    yield
    pipeline_scheduler.shutdown()
    logger.info("AgriMandi Intelligence shut down cleanly.")


app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_SUBTITLE,
    version="1.0.0",
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    openapi_url="/openapi.json" if not settings.is_production else None,
    lifespan=lifespan,
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(auth.router)
app.include_router(market_api.router)
app.include_router(analytics_api.router)
app.include_router(workspace_api.router)
app.include_router(admin_api.router)
app.include_router(pages.router)


@app.get("/health", tags=["System"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "demo_mode": settings.DEMO_MODE}


@app.get("/ready", tags=["System"])
def readiness_check():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    finally:
        db.close()


@app.exception_handler(AgriMandiError)
async def domain_error_handler(request: Request, exc: AgriMandiError):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})
    return error_templates.TemplateResponse(
        request=request,
        name="errors/error.html",
        context={"request": request, "status_code": exc.status_code, "title": "Request Error", "detail": exc.message},
        status_code=exc.status_code,
    )


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    titles = {401: "Authentication Required", 403: "Access Forbidden", 404: "Page Not Found"}
    return error_templates.TemplateResponse(
        request=request,
        name="errors/error.html",
        context={
            "request": request,
            "status_code": exc.status_code,
            "title": titles.get(exc.status_code, f"Error {exc.status_code}"),
            "detail": exc.detail,
        },
        status_code=exc.status_code,
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("Unhandled server exception at %s", request.url.path)
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=500, content={"detail": "An internal server error occurred."})
    return error_templates.TemplateResponse(
        request=request,
        name="errors/error.html",
        context={
            "request": request,
            "status_code": 500,
            "title": "Internal Server Error",
            "detail": "An unexpected error occurred while processing your request.",
        },
        status_code=500,
    )
