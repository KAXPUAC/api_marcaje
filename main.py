import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from oracleug.ora_db import Oradb
from v1.router.api import sync, recognize, auth, people, laboratorio, foto
from services.request_service import get_client_ip
from services.sqlite_store import sqlite_store

_DEFAULT_CORS_ORIGINS = ["https://localhost:5173", "http://localhost:5173"]

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

API_MODULES = [
    "Autenticación",
    "Reconocimiento Facial",
    "Sincronización",
    "Colaboradores y Docentes",
    "Laboratorio",
    "Fotografía",
]


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "si", "sí"}


def _resolve_app_env() -> tuple[str, str]:
    raw = os.getenv("APP_ENV", "development").strip().lower()
    if raw in {"prod", "production", "produccion", "producción"}:
        return "production", "Producción"
    if raw in {"beta", "staging", "stage"}:
        return "beta", "Beta"
    return "development", "Desarrollo"


def _resolve_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "")
    parsed = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return parsed or list(_DEFAULT_CORS_ORIGINS)


def _check_sqlite_health() -> bool:
    try:
        return sqlite_store.check_health()
    except Exception:
        return False


def _check_oracle_health() -> bool:
    try:
        return Oradb().check_health()
    except Exception:
        return False


def _get_health_status() -> dict[str, str]:
    sqlite_ok = _check_sqlite_health()
    oracle_ok = _check_oracle_health()
    all_ok = sqlite_ok and oracle_ok
    return {
        "status": "ok" if all_ok else "degraded",
        "sqlite": "ok" if sqlite_ok else "error",
        "oracle": "ok" if oracle_ok else "error",
    }


def _get_liveness_status() -> tuple[int, dict[str, str]]:
    sqlite_ok = _check_sqlite_health()
    if sqlite_ok:
        return 200, {"status": "ok", "sqlite": "ok"}
    return 503, {"status": "error", "sqlite": "error"}


def create_app(
    *,
    app_env: str | None = None,
    app_env_label: str | None = None,
    enable_docs: bool | None = None,
    cors_origins: list[str] | None = None,
) -> FastAPI:
    resolved_env, resolved_label = _resolve_app_env()
    env_key = app_env if app_env is not None else resolved_env
    env_label = app_env_label if app_env_label is not None else resolved_label
    docs_enabled = (
        enable_docs
        if enable_docs is not None
        else _parse_bool(os.getenv("ENABLE_DOCS"), default=(env_key != "production"))
    )
    allowed_origins = (
        list(cors_origins) if cors_origins is not None else _resolve_cors_origins()
    )

    fastapi_app = FastAPI(
        title="API de Marcaje",
        version="1.0.0",
        description=(
            "API institucional para el registro de asistencia de personal administrativo y "
            "docente, y el control de ingreso y egreso de estudiantes en laboratorios y "
            "salones de estudio, con reconocimiento facial y autenticación social."
        ),
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    fastapi_app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        max_age=86400,
    )

    @fastapi_app.middleware("http")
    async def set_client_ip(request: Request, call_next):
        """Deja la IP disponible en todas las peticiones GET y POST."""
        request.state.client_ip = get_client_ip(request)
        return await call_next(request)

    @fastapi_app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")

    @fastapi_app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def root_view(request: Request):
        health = _get_health_status()
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "title": fastapi_app.title,
                "version": fastapi_app.version,
                "description": fastapi_app.description,
                "app_env": env_key,
                "app_env_label": env_label,
                "status": health["status"],
                "sqlite_status": health["sqlite"],
                "oracle_status": health["oracle"],
                "docs_url": fastapi_app.docs_url,
                "redoc_url": fastapi_app.redoc_url,
                "health_url": "/health",
                "modules": API_MODULES,
            },
        )

    @fastapi_app.get("/health")
    def health_check():
        return _get_health_status()

    @fastapi_app.get("/health/live")
    def liveness_check():
        status_code, payload = _get_liveness_status()
        return JSONResponse(status_code=status_code, content=payload)

    fastapi_app.include_router(auth.router, prefix="/api/v1", tags=["Autenticación"])
    fastapi_app.include_router(
        recognize.router, prefix="/api/v1", tags=["Reconocimiento Facial"]
    )
    fastapi_app.include_router(sync.router, prefix="/api/v1", tags=["Sincronización"])
    fastapi_app.include_router(
        people.router, prefix="/api/v1", tags=["Colaboradores, Docentes"]
    )
    fastapi_app.include_router(
        laboratorio.router, prefix="/api/v1", tags=["Laboratorio"]
    )
    fastapi_app.include_router(foto.router, prefix="/api/v1", tags=["Fotografía"])

    return fastapi_app


APP_ENV, APP_ENV_LABEL = _resolve_app_env()
ENABLE_DOCS = _parse_bool(os.getenv("ENABLE_DOCS"), default=(APP_ENV != "production"))
origins = _resolve_cors_origins()

app = create_app(
    app_env=APP_ENV,
    app_env_label=APP_ENV_LABEL,
    enable_docs=ENABLE_DOCS,
    cors_origins=origins,
)
