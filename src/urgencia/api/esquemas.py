"""Pydantic v2 API schemas aligned with docs/api-spec.yml."""

from typing import Any

from pydantic import BaseModel, Field


class ErrorDetalle(BaseModel):
    """Standard error envelope body."""

    codigo: str
    mensaje: str
    detalles: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Standard error response envelope."""

    error: ErrorDetalle


class EventoAceptadoResponse(BaseModel):
    """Response for an accepted event."""

    resultado: str = "aceptado"
    event_id: str
    paciente_id: str
    episodio: int
    estado: str
    alertas_generadas: list[dict[str, Any]] = Field(default_factory=list)


class EventoDuplicadoResponse(BaseModel):
    """Response for an identical duplicate event."""

    resultado: str = "duplicado"
    event_id: str
    paciente_id: str


class EventoRechazadoResponse(BaseModel):
    """Response for a rejected event."""

    resultado: str = "rechazado"
    event_id: str
    paciente_id: str | None = None
    motivo_codigo: str
    motivo: str


class LoteRequest(BaseModel):
    """Batch event ingestion request."""

    eventos: list[dict[str, Any]]


class LoteResponse(BaseModel):
    """Batch event ingestion summary."""

    recibidos: int
    aceptados: int
    duplicados: int
    rechazados: list[EventoRechazadoResponse]
    alertas_generadas: int = 0
