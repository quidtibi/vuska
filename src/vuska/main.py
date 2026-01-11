from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from pathlib import Path
from .config import get_settings
from .database import engine, SessionLocal
from .models.base import Base
from .routers import health, stations, measurements, consolidation, auth, auto_fetch_status
from .yearly_database import close_all_yearly_engines
from .measurements_database import close_measurements_engine
from .services import auto_fetch_service as auto_fetch_module
from .services.auto_fetch_service import AutoFetchService
from .admin import create_admin
from .logging_config import setup_logging

settings = get_settings()

# Configura logging dal config
setup_logging(settings.log_level)

# Crea istanza del servizio auto_fetch con parametri dal config
auto_fetch_module.auto_fetch_service = AutoFetchService(
    fetch_timeout=settings.auto_fetch_timeout,
    cycle_timeout=settings.auto_fetch_cycle_timeout
)

# Crea le tabelle del database principale (in produzione usare Alembic)
Base.metadata.create_all(bind=engine)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gestisce startup e shutdown dell'applicazione.
    """
    # Startup
    import logging
    logger = logging.getLogger(__name__)
    logger.info("=" * 50)
    logger.info("Starting Vuska application...")
    logger.info("Starting auto_fetch_service...")
    auto_fetch_module.auto_fetch_service.start(
        SessionLocal,
        check_interval=settings.auto_fetch_check_interval
    )
    logger.info("Auto_fetch_service started successfully")
    logger.info("=" * 50)
    yield

    # Shutdown: chiudi tutti i servizi e gli engine
    logger.info("Shutting down Vuska application...")
    auto_fetch_module.auto_fetch_service.stop()
    close_measurements_engine()
    close_all_yearly_engines()
    engine.dispose()
    logger.info("Shutdown complete")

app = FastAPI(
    title=settings.api_title,
    version=settings.api_version,
    description=settings.api_description,
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configurare appropriatamente in produzione
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
api_prefix = "/apiV1"
app.include_router(health.router, prefix=api_prefix)
app.include_router(auth.router, prefix=api_prefix)
app.include_router(stations.router, prefix=api_prefix)
app.include_router(measurements.router, prefix=api_prefix)
app.include_router(consolidation.router, prefix=api_prefix)
app.include_router(auto_fetch_status.router, prefix=api_prefix)

# Setup SQLAdmin (monta su /admin)
admin = create_admin(app)

# Redirect da /admin a /admin/ per evitare 404 senza trailing slash
@app.get("/admin", include_in_schema=False)
async def admin_redirect():
    return RedirectResponse(url="/admin/")

# Mount static files (UI pubblica)
static_path = Path(__file__).parent.parent.parent / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
    # Serve index.html e altre pagine statiche come homepage
    app.mount("/", StaticFiles(directory=str(static_path), html=True), name="frontend")

@app.get("/apiV1")
async def root():
    """Root API endpoint - la UI principale è servita da /"""
    return {
        "message": "Vuska API",
        "version": settings.api_version,
        "docs": "/docs",
        "admin": "/admin"
    }
