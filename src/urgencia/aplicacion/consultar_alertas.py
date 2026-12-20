"""Application use case for read-only operational/clinical alerts queries."""

import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime

from urgencia.dominio.modelos import AlertaPersistida
from urgencia.dominio.puertos import Repositorio

_LOGGER = logging.getLogger("urgencia.aplicacion.consultar_alertas")

TIPOS_ALERTA_VALIDOS = frozenset(
    {"tiempo_excedido", "saturacion", "pendiente_de_box", "inconsistencia_camas"}
)


class ErrorConsultaAlertas(Exception):
    """Application validation error raised for invalid alert query parameters."""

    def __init__(
        self,
        codigo: str,
        mensaje: str,
        detalles: dict[str, object] | None = None,
    ) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
        self.detalles = detalles or {}


@dataclass(frozen=True, slots=True)
class ResultadoAlertas:
    """Read-only result returned by consultar_alertas."""

    total: int
    alertas: list[AlertaPersistida]


def _parse_fecha_filtro(valor: str, campo: str) -> datetime:
    """Parse YYYY-MM-DDTHH:MM filter timestamp or raise ErrorConsultaAlertas."""
    try:
        parsed = datetime.strptime(valor, "%Y-%m-%dT%H:%M")
    except ValueError as exc:
        raise ErrorConsultaAlertas(
            codigo="filtro_invalido",
            mensaje=f"Invalid {campo} format; expected YYYY-MM-DDTHH:MM",
            detalles={"campo": campo, "valor": valor},
        ) from exc
    return parsed


def consultar_alertas(
    repositorio: Repositorio,
    *,
    tipo: str | None = None,
    paciente_id: str | None = None,
    desde: str | None = None,
    hasta: str | None = None,
    limit: int = 100,
) -> ResultadoAlertas:
    """Query persisted alerts with optional filters without mutating state."""
    inicio_ns = time.perf_counter_ns()

    if tipo is not None and tipo not in TIPOS_ALERTA_VALIDOS:
        raise ErrorConsultaAlertas(
            codigo="filtro_invalido",
            mensaje=f"Unsupported alert tipo: {tipo}",
            detalles={"campo": "tipo", "valor": tipo},
        )
    if limit < 1 or limit > 500:
        raise ErrorConsultaAlertas(
            codigo="filtro_invalido",
            mensaje="limit must be between 1 and 500",
            detalles={"campo": "limit", "valor": limit},
        )

    desde_dt = _parse_fecha_filtro(desde, "desde") if desde is not None else None
    hasta_dt = _parse_fecha_filtro(hasta, "hasta") if hasta is not None else None

    if desde_dt is not None and hasta_dt is not None and desde_dt > hasta_dt:
        raise ErrorConsultaAlertas(
            codigo="filtro_invalido",
            mensaje="'desde' must not be later than 'hasta'",
            detalles={"desde": desde, "hasta": hasta},
        )

    total, alertas = repositorio.listar_alertas(
        tipo=tipo,
        paciente_id=paciente_id,
        desde=desde_dt,
        hasta=hasta_dt,
        limit=limit,
    )

    duracion_ms = round((time.perf_counter_ns() - inicio_ns) / 1_000_000, 2)
    _LOGGER.info(
        json.dumps(
            {
                "componente": "aplicacion",
                "operacion": "consultar_alertas",
                "tipo": tipo,
                "paciente_id": paciente_id,
                "total": total,
                "devueltas": len(alertas),
                "duracion_ms": duracion_ms,
            },
            ensure_ascii=False,
        )
    )
    return ResultadoAlertas(total=total, alertas=alertas)
