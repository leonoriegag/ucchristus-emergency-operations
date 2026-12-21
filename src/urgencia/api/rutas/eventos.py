"""HTTP routes for event ingestion and reception auditing."""

import asyncio
from typing import Any

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from urgencia.api.esquemas import (
    ErrorDetalle,
    ErrorResponse,
    EventoAceptadoResponse,
    EventoDuplicadoResponse,
    EventoRechazadoResponse,
    LoteRequest,
    LoteResponse,
)
from urgencia.aplicacion.procesar_evento import (
    ResultadoProcesamientoEvento,
    procesar_evento_crudo,
    procesar_evento_dict,
)
from urgencia.dominio.modelos import ResultadoRecepcion
from urgencia.dominio.puertos import Reloj
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

router = APIRouter(tags=["Events"])


def _map_resultado_http(res: ResultadoProcesamientoEvento) -> JSONResponse:
    if res.resultado is ResultadoRecepcion.ACEPTADO:
        body = EventoAceptadoResponse(
            event_id=res.event_id,
            paciente_id=res.paciente_id or "",
            episodio=res.episodio or 0,
            estado=res.estado.value if res.estado is not None else "",
            alertas_generadas=[],
        )
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=body.model_dump())

    if res.resultado is ResultadoRecepcion.DUPLICADO:
        body = EventoDuplicadoResponse(
            event_id=res.event_id,
            paciente_id=res.paciente_id or "",
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=body.model_dump())

    if res.es_error_formato:
        err = ErrorResponse(
            error=ErrorDetalle(
                codigo=res.motivo_codigo.value if res.motivo_codigo else "payload_invalido",
                mensaje=res.motivo or "Invalid event payload",
                detalles={"event_id": res.event_id},
            )
        )
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=err.model_dump())

    rechazo = EventoRechazadoResponse(
        event_id=res.event_id,
        paciente_id=res.paciente_id,
        motivo_codigo=res.motivo_codigo.value if res.motivo_codigo else "payload_invalido",
        motivo=res.motivo or "Event rejected",
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=rechazo.model_dump(),
    )


@router.post("/eventos")
async def post_evento(request: Request) -> JSONResponse:
    """Ingest a single event, auditing every reception including malformed payloads."""
    raw_body = await request.body()
    repo = RepositorioSQLite(request.app.state.config.URGENCIA_BD)
    reloj = request.app.state.reloj
    resultado = await asyncio.to_thread(procesar_evento_crudo, raw_body, repo, reloj)
    return _map_resultado_http(resultado)


def _procesar_lote(
    eventos: list[dict[str, Any]],
    repo: RepositorioSQLite,
    reloj: Reloj,
) -> LoteResponse:
    """Process batch items sequentially, each in its own transaction."""
    aceptados = 0
    duplicados = 0
    rechazados: list[EventoRechazadoResponse] = []

    for item in eventos:
        res = procesar_evento_dict(item, repo, reloj)
        if res.resultado is ResultadoRecepcion.ACEPTADO:
            aceptados += 1
        elif res.resultado is ResultadoRecepcion.DUPLICADO:
            duplicados += 1
        else:
            rechazados.append(
                EventoRechazadoResponse(
                    event_id=res.event_id,
                    paciente_id=res.paciente_id,
                    motivo_codigo=(
                        res.motivo_codigo.value if res.motivo_codigo else "payload_invalido"
                    ),
                    motivo=res.motivo or "Event rejected",
                )
            )

    return LoteResponse(
        recibidos=len(eventos),
        aceptados=aceptados,
        duplicados=duplicados,
        rechazados=rechazados,
        alertas_generadas=0,
    )


@router.post("/eventos/lote", response_model=LoteResponse)
async def post_eventos_lote(lote: LoteRequest, request: Request) -> LoteResponse:
    """Ingest a batch of events sequentially off the event loop."""
    repo = RepositorioSQLite(request.app.state.config.URGENCIA_BD)
    reloj = request.app.state.reloj
    return await asyncio.to_thread(_procesar_lote, lote.eventos, repo, reloj)
