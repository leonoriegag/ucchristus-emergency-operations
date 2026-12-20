"""Pure domain port contracts and DTOs for external dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, TypeVar, runtime_checkable

from urgencia.dominio.modelos import (
    AlertaDominio,
    AlertaPersistida,
    CambioEstadoDominio,
    EpisodioPaciente,
    EventoRecibidoRegistro,
    ResultadoEvaluacionTemporal,
)

T = TypeVar("T")


class ErrorConectorCamas(Exception):
    """Port-level error raised when querying the external bed system fails."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


class ConflictoIntegridadError(Exception):
    """Port-level error raised when persistence detects a uniqueness/integrity conflict."""

    def __init__(self, mensaje: str, *, codigo: str | None = None) -> None:
        super().__init__(mensaje)
        self.codigo = codigo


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


@dataclass(frozen=True, slots=True)
class AsignacionBoxRegistro:
    """Persisted box-assignment command row (parent of intento_asignacion)."""

    clave: str
    paciente_id: str
    episodio: int
    estado: str
    box: str | None
    total_intentos: int
    ultimo_error: str | None
    en_curso_desde: datetime | None


@dataclass(frozen=True, slots=True)
class IntentoAsignacionRegistro:
    """Append-only record of one HTTP attempt to the bed system."""

    clave: str
    numero_intento: int
    resultado: EstadoIntentoCamas
    codigo_http: int | None
    latencia_ms: int
    box: str | None
    creado_en: datetime


@runtime_checkable
class Reloj(Protocol):
    """Operational clock port for wall-clock metadata and default query time."""

    def ahora(self) -> datetime:
        """Return the current operational local naive datetime."""
        ...


@runtime_checkable
class Repositorio(Protocol):
    """Persistence port providing atomic unit-of-work boundaries and state access."""

    @property
    def en_transaccion(self) -> bool:
        """Whether a write unit of work is currently open on this repository instance."""
        ...

    def ejecutar_en_transaccion(self, fn: Callable[["Repositorio"], T]) -> T:
        """Execute a callback inside an atomic write transaction."""
        ...

    def obtener_reloj_dominio(self) -> datetime | None:
        """Return the highest domain timestamp observed so far, if any."""
        ...

    def actualizar_reloj_dominio(self, momento: datetime) -> None:
        """Persist a new domain clock timestamp monotonically."""
        ...

    def listar_episodios_en_cola(self) -> list[EpisodioPaciente]:
        """Return all episodes currently in EN_COLA state."""
        ...

    def listar_claves_alerta_excedido(self) -> set[tuple[str, int]]:
        """Return (paciente_id, episodio) keys that already have a tiempo_excedido alert."""
        ...

    def obtener_ultima_saturacion_en(self) -> datetime | None:
        """Return the emitida_en timestamp of the most recent saturacion alert, if any."""
        ...

    def registrar_evaluacion_temporal(self, resultado: ResultadoEvaluacionTemporal) -> None:
        """Persist escalations and alerts produced by temporal evaluation idempotently."""
        ...

    def guardar_episodio(
        self,
        episodio: EpisodioPaciente,
        cambio: CambioEstadoDominio | None = None,
    ) -> None:
        """Persist an episode snapshot and optional state-change audit record atomically."""
        ...

    def registrar_cambio_estado(self, cambio: CambioEstadoDominio) -> None:
        """Append an immutable state-change audit record."""
        ...

    def obtener_episodio(self, paciente_id: str) -> EpisodioPaciente | None:
        """Return the current or most recent episode snapshot for a patient, if any."""
        ...

    def obtener_evento_original(self, event_id: str) -> EventoRecibidoRegistro | None:
        """Return the original non-duplicate reception record for an event_id, if any."""
        ...

    def registrar_evento_recibido(self, registro: EventoRecibidoRegistro) -> None:
        """Append an immutable reception audit record to evento_recibido."""
        ...

    def listar_alertas(
        self,
        *,
        tipo: str | None = None,
        paciente_id: str | None = None,
        desde: datetime | None = None,
        hasta: datetime | None = None,
        limit: int = 100,
    ) -> tuple[int, list[AlertaPersistida]]:
        """Return (total_matching, alerts) filtered and ordered deterministically."""
        ...

    def asegurar_asignacion_box(
        self,
        clave: str,
        paciente_id: str,
        episodio: int,
        en_curso_desde: datetime,
    ) -> AsignacionBoxRegistro:
        """Insert a parent asignacion_box row if missing; return the stored row."""
        ...

    def registrar_intento_asignacion(self, intento: IntentoAsignacionRegistro) -> None:
        """Append one HTTP attempt and update asignacion_box attempt counters."""
        ...

    def listar_intentos_asignacion(self, clave: str) -> list[IntentoAsignacionRegistro]:
        """Return attempts for clave ordered by numero_intento ascending."""
        ...

    def obtener_asignacion_box(self, clave: str) -> AsignacionBoxRegistro | None:
        """Return the parent assignment row for clave, if any."""
        ...

    def buscar_box_activo(self, box: str) -> AsignacionBoxRegistro | None:
        """Return the BOX_ASIGNADO row that holds box, if any."""
        ...

    def reclamar_asignacion_box(
        self,
        clave: str,
        paciente_id: str,
        episodio: int,
        en_curso_desde: datetime,
    ) -> AsignacionBoxRegistro:
        """Claim EN_CURSO for clave, preserving box, attempts, and last error."""
        ...

    def actualizar_cierre_asignacion(
        self,
        clave: str,
        estado: str,
        box: str | None,
        ultimo_error: str | None,
    ) -> AsignacionBoxRegistro:
        """Update assignment close fields without changing attempt counters."""
        ...

    def registrar_alerta(self, alerta: AlertaDominio) -> None:
        """Insert an alert when clave_dedup is new; ignore duplicates."""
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
