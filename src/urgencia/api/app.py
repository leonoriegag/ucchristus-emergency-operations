"""FastAPI application factory for the Emergency Triage Service."""

from fastapi import FastAPI

from urgencia.api.rutas.alertas import router as alertas_router
from urgencia.api.rutas.cola import router as cola_router
from urgencia.api.rutas.eventos import router as eventos_router
from urgencia.api.rutas.salud import router as salud_router
from urgencia.config import UrgenciaConfig
from urgencia.dominio.puertos import Reloj
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.reloj import RelojSistema


def create_app(config: UrgenciaConfig | None = None, reloj: Reloj | None = None) -> FastAPI:
    """Create and configure the urgencia FastAPI application."""
    resolved_config = config or UrgenciaConfig()
    aplicar_migraciones(resolved_config.URGENCIA_BD)
    app = FastAPI(
        title="Emergency Triage & Bed Assignment Service",
        version="0.1.0",
    )
    app.state.config = resolved_config
    app.state.reloj = reloj or RelojSistema()
    app.include_router(salud_router)
    app.include_router(eventos_router)
    app.include_router(cola_router)
    app.include_router(alertas_router)
    return app
