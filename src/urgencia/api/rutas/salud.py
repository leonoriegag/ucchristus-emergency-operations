"""Health check route for the Emergency Triage Service."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from urgencia.infraestructura.persistencia.bd import obtener_version_esquema

router = APIRouter(tags=["Observability"])


class SaludResponse(BaseModel):
    """Health check response schema aligned with docs/api-spec.yml."""

    estado: str
    version_esquema: int
    ultimo_contacto_camas: dict[str, object] | None = None


@router.get("/salud", response_model=SaludResponse)
def get_salud(request: Request) -> SaludResponse:
    """Return service health status and live SQLite schema version."""
    config = request.app.state.config
    version_esquema = obtener_version_esquema(config.URGENCIA_BD)
    return SaludResponse(
        estado="ok",
        version_esquema=version_esquema,
        ultimo_contacto_camas=None,
    )
