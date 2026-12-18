"""HTTP routes for read-only prioritized queue queries."""

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import JSONResponse

from urgencia.api.esquemas import (
    ColaItem,
    ColaResponse,
    ErrorDetalle,
    ErrorResponse,
)
from urgencia.aplicacion.consultar_cola import (
    ErrorReferenciaInvalida,
    ErrorReferenciaPasada,
    consultar_cola,
    tiempos_objetivo_desde_config,
)
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

router = APIRouter(tags=["Queue"])


@router.get("/cola", response_model=ColaResponse)
def get_cola(
    request: Request,
    referencia: str | None = Query(default=None),
) -> ColaResponse | JSONResponse:
    """Return the prioritized EN_COLA waiting list at referencia (read-only)."""
    config = request.app.state.config
    repo = RepositorioSQLite(config.URGENCIA_BD)
    reloj = request.app.state.reloj
    tiempos_objetivo = tiempos_objetivo_desde_config(config.tiempos_objetivo)

    try:
        resultado = consultar_cola(repo, reloj, tiempos_objetivo, referencia=referencia)
    except (ErrorReferenciaPasada, ErrorReferenciaInvalida) as exc:
        err = ErrorResponse(
            error=ErrorDetalle(
                codigo=exc.codigo,
                mensaje=exc.mensaje,
                detalles=exc.detalles,
            )
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=err.model_dump(),
        )

    return ColaResponse(
        referencia=resultado.referencia,
        total=resultado.total,
        cola=[
            ColaItem(
                posicion=item.posicion,
                paciente_id=item.paciente_id,
                categoria=item.categoria,
                categoria_efectiva=item.categoria_efectiva,
                escalada=item.escalada,
                motivo=item.motivo,
                triage_en=item.triage_en,
                espera_min=item.espera_min,
                tiempo_objetivo_min=item.tiempo_objetivo_min,
                excedido=item.excedido,
                exceso_min=item.exceso_min,
                estado_box=item.estado_box,
                box=item.box,
            )
            for item in resultado.cola
        ],
    )
