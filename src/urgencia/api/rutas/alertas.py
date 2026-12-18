"""HTTP routes for read-only operational and clinical alerts queries."""

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from urgencia.api.errores import respuesta_error
from urgencia.api.esquemas import AlertaItemResponse, AlertasResponse
from urgencia.aplicacion.consultar_alertas import ErrorConsultaAlertas, consultar_alertas
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

router = APIRouter(tags=["Alerts"])


@router.get("/alertas", response_model=AlertasResponse)
def get_alertas(
    request: Request,
    tipo: str | None = Query(default=None),
    paciente_id: str | None = Query(default=None),
    desde: str | None = Query(default=None),
    hasta: str | None = Query(default=None),
    limit: int = Query(default=100),
) -> AlertasResponse | JSONResponse:
    """Return persisted alerts with optional filtering (read-only)."""
    config = request.app.state.config
    repo = RepositorioSQLite(config.URGENCIA_BD)

    try:
        resultado = consultar_alertas(
            repo,
            tipo=tipo,
            paciente_id=paciente_id,
            desde=desde,
            hasta=hasta,
            limit=limit,
        )
    except ErrorConsultaAlertas as exc:
        return respuesta_error(exc.codigo, exc.mensaje, detalles=exc.detalles)

    return AlertasResponse(
        total=resultado.total,
        alertas=[
            AlertaItemResponse(
                id=a.id,
                tipo=a.tipo,
                emitida_en=a.emitida_en.strftime("%Y-%m-%dT%H:%M"),
                desde_en=a.desde_en.strftime("%Y-%m-%dT%H:%M"),
                paciente_id=a.paciente_id,
                episodio=a.episodio,
                datos=a.datos,
            )
            for a in resultado.alertas
        ],
    )
