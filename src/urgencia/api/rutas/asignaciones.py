"""HTTP route for one-episode box assignment."""

import asyncio
import json
import logging
import time
from typing import Any

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from urgencia.api.errores import respuesta_error
from urgencia.aplicacion.asignar_box import ErrorAsignarBox, ResultadoAsignarBox, asignar_box
from urgencia.aplicacion.consultar_cola import tiempos_objetivo_desde_config
from urgencia.infraestructura.camas.conector_http import ConectorCamasHTTP
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

router = APIRouter(tags=["Box Assignments"])
_LOGGER = logging.getLogger("urgencia.api.asignaciones")

_CONFLICTO = frozenset(
    {
        "sin_elegible",
        "paciente_desconocido",
        "paciente_no_en_cola",
        "episodio_ya_no_en_cola",
        "conflicto_episodio",
        "conflicto_clave",
        "conflicto_integridad",
    }
)


@router.post("/asignaciones-box")
async def post_asignaciones_box(request: Request) -> JSONResponse:
    """Assign one eligible episode, or the named patient, through the bed system."""
    inicio_ns = time.perf_counter_ns()
    paciente_id, error = await _leer_paciente_id(request)
    if error is not None:
        return error

    try:
        resultado = await asyncio.to_thread(_asignar_en_hilo, request.app.state, paciente_id)
    except ErrorAsignarBox as exc:
        _registrar(inicio_ns, paciente_id, None, exc.codigo, None)
        status_code = (
            status.HTTP_409_CONFLICT
            if exc.codigo in _CONFLICTO
            else status.HTTP_422_UNPROCESSABLE_CONTENT
        )
        return respuesta_error(
            exc.codigo,
            exc.mensaje,
            detalles=exc.detalles,
            status_code=status_code,
        )

    cuerpo = {
        "estado": resultado.estado,
        "paciente_id": resultado.paciente_id,
        "clave": resultado.clave,
        "box": resultado.box,
        "intentos": resultado.intentos,
        "ultimo_error": resultado.ultimo_error,
    }
    codigo = status.HTTP_201_CREATED if resultado.creado else status.HTTP_200_OK
    _registrar(
        inicio_ns,
        resultado.paciente_id,
        resultado.clave,
        resultado.estado,
        resultado.intentos,
    )
    return JSONResponse(status_code=codigo, content=cuerpo)


def _asignar_en_hilo(state: Any, paciente_id: str | None) -> ResultadoAsignarBox:
    """Run the synchronous use case off the ASGI event loop."""
    config = state.config
    conector = getattr(state, "conector", None)
    if conector is None:
        conector = ConectorCamasHTTP(config.URL_CAMAS, config.CAMAS_TIMEOUT_SEG)
    return asignar_box(
        RepositorioSQLite(config.URGENCIA_BD),
        conector,
        state.reloj,
        tiempos_objetivo_desde_config(config.tiempos_objetivo),
        paciente_id=paciente_id,
        reintentos_max=config.CAMAS_REINTENTOS_MAX,
        ttl_seg=config.ASIGNACION_EN_CURSO_TTL_SEG,
    )


async def _leer_paciente_id(request: Request) -> tuple[str | None, JSONResponse | None]:
    """Parse an optional JSON object body into a patient id or an error response."""
    raw = await request.body()
    if not raw.strip():
        return None, None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None, respuesta_error(
            "payload_invalido",
            "Request body must be a JSON object",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not isinstance(data, dict):
        return None, respuesta_error(
            "payload_invalido",
            "Request body must be a JSON object",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if "paciente_id" not in data or data["paciente_id"] is None:
        return None, None
    paciente_id = data["paciente_id"]
    if not isinstance(paciente_id, str) or not paciente_id.strip():
        return None, respuesta_error(
            "payload_invalido",
            "paciente_id must be a non-empty string",
        )
    return paciente_id.strip(), None


def _registrar(
    inicio_ns: int,
    paciente_id: str | None,
    clave: str | None,
    resultado: str,
    intentos: int | None,
) -> None:
    duracion_ms = round((time.perf_counter_ns() - inicio_ns) / 1_000_000, 2)
    _LOGGER.info(
        json.dumps(
            {
                "componente": "api",
                "operacion": "asignar_box",
                "paciente_id": paciente_id,
                "clave": clave,
                "resultado": resultado,
                "intentos": intentos,
                "duracion_ms": duracion_ms,
            },
            ensure_ascii=False,
        )
    )
