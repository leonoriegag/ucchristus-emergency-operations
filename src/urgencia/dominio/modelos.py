"""Pure domain models, enums, and immutable value objects."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class EstadoEpisodio(StrEnum):
    """Emergency episode lifecycle states."""

    REGISTRADO = "REGISTRADO"
    EN_COLA = "EN_COLA"
    EN_ATENCION = "EN_ATENCION"
    CERRADO = "CERRADO"


class EstadoBox(StrEnum):
    """Box assignment states orthogonal to the episode lifecycle."""

    SIN_ASIGNAR = "SIN_ASIGNAR"
    PENDIENTE_DE_BOX = "PENDIENTE_DE_BOX"
    BOX_ASIGNADO = "BOX_ASIGNADO"


class TipoEvento(StrEnum):
    """Contract-bound emergency event types."""

    LLEGADA = "llegada"
    TRIAGE = "triage"
    INICIO_ATENCION = "inicio_atencion"
    ALTA = "alta"
    HOSPITALIZACION = "hospitalizacion"


class MotivoRechazo(StrEnum):
    """Stable rejection codes for invalid events or transitions."""

    PACIENTE_DESCONOCIDO = "paciente_desconocido"
    TRANSICION_INVALIDA = "transicion_invalida"
    LLEGADA_REPETIDA = "llegada_repetida"
    TIEMPO_NO_MONOTONICO = "tiempo_no_monotonico"
    PAYLOAD_INVALIDO = "payload_invalido"
    DUPLICADO_INCONSISTENTE = "duplicado_inconsistente"
    ERROR_PROCESAMIENTO = "error_procesamiento"


class ResultadoRecepcion(StrEnum):
    """Append-only reception audit outcome for an incoming event."""

    ACEPTADO = "aceptado"
    DUPLICADO = "duplicado"
    RECHAZADO = "rechazado"


@dataclass(frozen=True, slots=True)
class EpisodioPaciente:
    """Immutable snapshot of a patient's current or most recent episode."""

    paciente_id: str
    episodio: int
    estado: EstadoEpisodio
    llegada_en: datetime
    ultimo_evento_en: datetime
    categoria: int | None = None
    triage_en: datetime | None = None
    triage_event_id: str | None = None
    atencion_en: datetime | None = None
    box_evento: str | None = None
    cierre_en: datetime | None = None
    tipo_cierre: TipoEvento | None = None
    escalada_a: int | None = None
    estado_box: EstadoBox = EstadoBox.SIN_ASIGNAR
    box: str | None = None


@dataclass(frozen=True, slots=True)
class EventoDominio:
    """Validated or candidate incoming domain event."""

    event_id: str
    paciente_id: str
    tipo: str | TipoEvento
    fecha_hora: datetime
    categoria: int | None = None
    box: str | None = None


@dataclass(frozen=True, slots=True)
class CambioEstadoDominio:
    """Audit record describing a state transition or priority escalation."""

    paciente_id: str
    episodio: int
    tipo: str
    desde: str
    hasta: str
    ocurrido_en: datetime
    registrado_en: datetime
    causa_tipo: str
    causa_id: str
    detalle: str | None = None


@dataclass(frozen=True, slots=True)
class ResultadoTransicion:
    """Outcome of applying an event to an episode in the state machine."""

    aceptado: bool
    episodio_nuevo: EpisodioPaciente | None = None
    cambio_estado: CambioEstadoDominio | None = None
    motivo_codigo: MotivoRechazo | None = None
    detalle: str | None = None


@dataclass(frozen=True, slots=True)
class TiemposObjetivo:
    """Configured target wait times in minutes by triage category (1..5)."""

    objetivos: dict[int, int] = field(default_factory=lambda: {1: 0, 2: 10, 3: 60, 4: 120, 5: 240})

    def para_categoria(self, categoria: int) -> int:
        """Return target wait minutes for the given base category."""
        if categoria not in self.objetivos:
            raise ValueError(f"Unsupported triage category: {categoria}")
        return self.objetivos[categoria]


@dataclass(frozen=True, slots=True)
class EntradaCola:
    """Prioritized waiting queue entry at a reference timestamp."""

    posicion: int
    paciente_id: str
    episodio: int
    categoria_base: int
    categoria_efectiva: int
    escalada: bool
    espera_min: int
    excedido: bool
    exceso_min: int
    motivo: str | None
    estado_box: EstadoBox
    box: str | None


@dataclass(frozen=True, slots=True)
class AlertaDominio:
    """Domain alert emitted by temporal evaluation."""

    tipo: str
    emitida_en: datetime
    desde_en: datetime
    clave_dedup: str
    paciente_id: str | None = None
    episodio: int | None = None
    datos: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AlertaPersistida:
    """Persisted alert read model returned by repository queries."""

    id: int
    tipo: str
    emitida_en: datetime
    desde_en: datetime
    paciente_id: str | None = None
    episodio: int | None = None
    datos: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ResultadoEvaluacionTemporal:
    """Non-mutating result of evaluating waiting episodes at a reference timestamp."""

    episodios_escalados: tuple[EpisodioPaciente, ...] = ()
    cambios_escalamiento: tuple[CambioEstadoDominio, ...] = ()
    alertas_tiempo_excedido: tuple[AlertaDominio, ...] = ()
    alerta_saturacion: AlertaDominio | None = None


@dataclass(frozen=True, slots=True)
class EventoRecibidoRegistro:
    """Immutable append-only audit record for an incoming event reception."""

    event_id: str
    payload_json: str
    payload_hash: str
    resultado: ResultadoRecepcion
    recibido_en: datetime
    paciente_id: str | None = None
    episodio: int | None = None
    tipo: TipoEvento | None = None
    fecha_hora: datetime | None = None
    categoria: int | None = None
    box: str | None = None
    motivo_codigo: MotivoRechazo | None = None
