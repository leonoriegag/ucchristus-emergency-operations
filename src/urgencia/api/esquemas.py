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


class ColaItem(BaseModel):
    """Prioritized waiting queue entry aligned with docs/api-spec.yml."""

    posicion: int
    paciente_id: str
    categoria: int
    categoria_efectiva: int
    escalada: bool
    motivo: str | None = None
    triage_en: str
    espera_min: int
    tiempo_objetivo_min: int
    excedido: bool
    exceso_min: int
    estado_box: str
    box: str | None = None


class ColaResponse(BaseModel):
    """Prioritized waiting queue response envelope."""

    referencia: str
    total: int
    cola: list[ColaItem]


class AlertaItemResponse(BaseModel):
    """Serialized operational/clinical alert item."""

    id: int
    tipo: str
    emitida_en: str
    desde_en: str
    paciente_id: str | None = None
    episodio: int | None = None
    datos: dict[str, object]


class AlertasResponse(BaseModel):
    """Paginated/filtered alerts query response envelope."""

    total: int
    alertas: list[AlertaItemResponse]
