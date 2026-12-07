from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from oracleug.ora_db import Oradb
from v1.router.api import sync, recognize, auth, people, laboratorio, foto
from services.request_service import get_client_ip
from services.sqlite_store import sqlite_store

app = FastAPI(title="API de Marcaje", version="1.0.0",
              description="API para el sistema de marcaje de personal y docentes, con reconocimiento facial y autenticación social.")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

API_MODULES = [
    "Autenticación",
    "Reconocimiento Facial",
    "Sincronización",
    "Colaboradores y Docentes",
    "Laboratorio",
    "Fotografía",
]

origins = ["https://localhost:5173", "http://localhost:5173"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    max_age=86400
)


@app.middleware("http")
async def set_client_ip(request: Request, call_next):
    """Deja la IP disponible en todas las peticiones GET y POST."""
    request.state.client_ip = get_client_ip(request)
    return await call_next(request)


def _check_oracle_health() -> bool:
    try:
        return Oradb().check_health()
    except Exception:
        return False


def _get_health_status() -> dict[str, str]:
    try:
        sqlite_ok = sqlite_store.check_health()
    except Exception:
        sqlite_ok = False
    oracle_ok = _check_oracle_health()
    all_ok = sqlite_ok and oracle_ok
    return {
        "status": "ok" if all_ok else "degraded",
        "sqlite": "ok" if sqlite_ok else "error",
        "oracle": "ok" if oracle_ok else "error",
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def root_view(request: Request):
    health = _get_health_status()
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "title": app.title,
            "version": app.version,
            "description": app.description,
            "status": health["status"],
            "sqlite_status": health["sqlite"],
            "oracle_status": health["oracle"],
            "docs_url": app.docs_url,
            "redoc_url": app.redoc_url,
            "health_url": "/health",
            "modules": API_MODULES,
        },
    )


@app.get("/health")
def health_check():
    return _get_health_status()


app.include_router(auth.router, prefix="/api/v1", tags=["Autenticación"])
app.include_router(recognize.router, prefix="/api/v1", tags=["Reconocimiento Facial"])
app.include_router(sync.router, prefix="/api/v1", tags=["Sincronización"])
app.include_router(people.router, prefix="/api/v1", tags=["Colaboradores, Docentes"])
app.include_router(laboratorio.router, prefix="/api/v1", tags=["Laboratorio"])
app.include_router(foto.router, prefix="/api/v1", tags=["Fotografía"])
