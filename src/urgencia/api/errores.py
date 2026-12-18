"""Centralized HTTP error-envelope mapping for API routes."""

from fastapi import status
from fastapi.responses import JSONResponse

from urgencia.api.esquemas import ErrorDetalle, ErrorResponse


def respuesta_error(
    codigo: str,
    mensaje: str,
    *,
    detalles: dict[str, object] | None = None,
    status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT,
) -> JSONResponse:
    """Build a standard JSON error envelope response."""
    err = ErrorResponse(
        error=ErrorDetalle(
            codigo=codigo,
            mensaje=mensaje,
            detalles=detalles or {},
        )
    )
    return JSONResponse(status_code=status_code, content=err.model_dump())
