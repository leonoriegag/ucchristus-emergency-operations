"""FastAPI application factory for the Simulated Bed System."""

import json
import logging
from collections.abc import Callable

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse

from simulador_camas.config import SimuladorConfig
from simulador_camas.servicio import ControlInvalido, ServicioCamas

logger = logging.getLogger("simulador_camas")


def create_app(
    config: SimuladorConfig | None = None,
    dormir: Callable[[float], None] | None = None,
) -> FastAPI:
    """Create and configure the simulador_camas FastAPI application."""
    resolved_config = config or SimuladorConfig()
    servicio = ServicioCamas(resolved_config, dormir=dormir)
    app = FastAPI(
        title="Simulated Bed System",
        version="0.1.0",
    )
    app.state.config = resolved_config
    app.state.servicio = servicio

    @app.get("/estado")
    def obtener_estado() -> dict[str, list[dict[str, str]]]:
        return {"asignaciones": servicio.listar_asignaciones()}

    @app.post("/asignar")
    def asignar(payload: object = Depends(_leer_json)) -> Response:
        if not isinstance(payload, dict):
            _registrar("", "", "solicitud_invalida", None, 0)
            return JSONResponse({"error": "solicitud_invalida"}, status_code=422)
        paciente_id = payload.get("paciente_id")
        clave = payload.get("clave")
        if not _texto_presente(paciente_id) or not _texto_presente(clave):
            _registrar(
                clave if isinstance(clave, str) else "",
                paciente_id if isinstance(paciente_id, str) else "",
                "solicitud_invalida",
                None,
                0,
            )
            return JSONResponse({"error": "solicitud_invalida"}, status_code=422)
        resultado = servicio.asignar(paciente_id, clave)
        _registrar(
            resultado.clave,
            resultado.paciente_id,
            resultado.resultado,
            resultado.box,
            int(resultado.espera_seg * 1000),
        )
        if resultado.codigo_http == 503:
            return Response(status_code=503)
        return JSONResponse(
            {"paciente_id": resultado.paciente_id, "box": resultado.box},
            status_code=200,
        )

    @app.post("/control")
    def controlar(payload: object = Depends(_leer_json)) -> JSONResponse:
        if not isinstance(payload, dict):
            return JSONResponse({"error": "solicitud_invalida"}, status_code=422)
        try:
            estado = servicio.aplicar_control(
                campos=set(payload),
                fallos_consecutivos=payload.get("fallos_consecutivos"),
                retardo_seg=payload.get("retardo_seg"),
            )
        except ControlInvalido:
            return JSONResponse({"error": "solicitud_invalida"}, status_code=422)
        return JSONResponse(estado)

    return app


async def _leer_json(request: Request) -> object:
    cuerpo = await request.body()
    if not cuerpo:
        return None
    try:
        return json.loads(cuerpo)
    except json.JSONDecodeError:
        return None


def _texto_presente(valor: object) -> bool:
    return isinstance(valor, str) and valor.strip() != ""


def _registrar(
    clave: str,
    paciente_id: str,
    resultado: str,
    box: str | None,
    latencia_ms: int,
) -> None:
    logger.info(
        json.dumps(
            {
                "componente": "simulador_camas",
                "clave": clave,
                "paciente_id": paciente_id,
                "resultado": resultado,
                "box": box,
                "latencia_ms": latencia_ms,
            }
        )
    )
