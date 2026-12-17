"""FastAPI application factory for the Emergency Triage Service."""

from fastapi import FastAPI

from urgencia.api.rutas.salud import router as salud_router
from urgencia.config import UrgenciaConfig


def create_app(config: UrgenciaConfig | None = None) -> FastAPI:
    """Create and configure the urgencia FastAPI application."""
    resolved_config = config or UrgenciaConfig()
    app = FastAPI(
        title="Emergency Triage & Bed Assignment Service",
        version="0.1.0",
    )
    app.state.config = resolved_config
    app.include_router(salud_router)
    return app
