"""FastAPI application factory for the Emergency Triage Service."""

import asyncio
import contextlib
from collections.abc import AsyncIterator

from fastapi import FastAPI

from urgencia.api.rutas.alertas import router as alertas_router
from urgencia.api.rutas.asignaciones import router as asignaciones_router
from urgencia.api.rutas.cola import router as cola_router
from urgencia.api.rutas.eventos import router as eventos_router
from urgencia.api.rutas.salud import router as salud_router
from urgencia.aplicacion.planificador_temporal import ejecutar_ciclo_temporal
from urgencia.config import UrgenciaConfig
from urgencia.dominio.puertos import Reloj
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.reloj import RelojSistema


async def _bucle_evaluacion_temporal(config: UrgenciaConfig, reloj: Reloj) -> None:
    """Periodically run temporal evaluations without blocking the ASGI event loop."""
    while True:
        await asyncio.sleep(config.EVALUACION_INTERVALO_SEG)
        await asyncio.to_thread(ejecutar_ciclo_temporal, config, reloj)


def create_app(config: UrgenciaConfig | None = None, reloj: Reloj | None = None) -> FastAPI:
    """Create and configure the urgencia FastAPI application."""
    resolved_config = config or UrgenciaConfig()
    resolved_reloj = reloj or RelojSistema()
    aplicar_migraciones(resolved_config.URGENCIA_BD)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        tarea: asyncio.Task[None] | None = None
        if resolved_config.EVALUACION_AUTONOMA_HABILITADA:
            tarea = asyncio.create_task(_bucle_evaluacion_temporal(resolved_config, resolved_reloj))
        try:
            yield
        finally:
            if tarea is not None:
                tarea.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await tarea

    app = FastAPI(
        title="Emergency Triage & Bed Assignment Service",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.config = resolved_config
    app.state.reloj = resolved_reloj
    app.include_router(salud_router)
    app.include_router(eventos_router)
    app.include_router(cola_router)
    app.include_router(alertas_router)
    app.include_router(asignaciones_router)
    return app
