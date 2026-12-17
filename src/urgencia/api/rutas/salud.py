"""Health check route for the Emergency Triage Service."""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["Observability"])


class SaludResponse(BaseModel):
    """Health check response schema aligned with docs/api-spec.yml."""

    estado: str
    version_esquema: int
    ultimo_contacto_camas: dict[str, object] | None = None


@router.get("/salud", response_model=SaludResponse)
def get_salud() -> SaludResponse:
    """Return service health status and bootstrap schema version."""
    return SaludResponse(
        estado="ok",
        version_esquema=0,
        ultimo_contacto_camas=None,
    )
