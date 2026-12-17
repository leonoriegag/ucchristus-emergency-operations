"""Pure domain port contracts and DTOs for external dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, TypeVar, runtime_checkable

T = TypeVar("T")


class ErrorConectorCamas(Exception):
    """Port-level error raised when querying the external bed system fails."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


class EstadoIntentoCamas(StrEnum):
    """Classified outcome of a single HTTP attempt to the bed system."""

    OK = "ok"
    TIMEOUT = "timeout"
    ERROR_CONEXION = "error_conexion"
    HTTP_503 = "http_503"
    HTTP_5XX = "http_5xx"
    HTTP_4XX = "http_4xx"
    RESPUESTA_INVALIDA = "respuesta_invalida"


@dataclass(frozen=True, slots=True)
class ResultadoAsignacionCamas:
    """Result of a single POST /asignar call against the bed system."""

    estado: EstadoIntentoCamas
    paciente_id: str
    clave: str
    box: str | None = None
    codigo_http: int | None = None
    latencia_ms: int = 0
    detalle_error: str | None = None


@dataclass(frozen=True, slots=True)
class AsignacionExterna:
    """Bed assignment entry returned by GET /estado on the bed system."""

    clave: str
    paciente_id: str
    box: str


@runtime_checkable
class Reloj(Protocol):
    """Operational clock port for wall-clock metadata and default query time."""

    def ahora(self) -> datetime:
        """Return the current operational local naive datetime."""
        ...


@runtime_checkable
class Repositorio(Protocol):
    """Persistence port providing atomic unit-of-work boundaries and state access."""

    def ejecutar_en_transaccion(self, fn: Callable[["Repositorio"], T]) -> T:
        """Execute a callback inside an atomic write transaction."""
        ...

    def obtener_reloj_dominio(self) -> datetime | None:
        """Return the highest domain timestamp observed so far, if any."""
        ...

    def actualizar_reloj_dominio(self, momento: datetime) -> None:
        """Persist a new domain clock timestamp."""
        ...


@runtime_checkable
class ConectorCamas(Protocol):
    """External bed-system port modeled from 05_urgencia/sistema_camas_simulado.md."""

    def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
        """Execute a single POST /asignar attempt with the given idempotency key."""
        ...

    def consultar_estado(self) -> list[AsignacionExterna]:
        """Fetch recorded assignments from GET /estado."""
        ...
