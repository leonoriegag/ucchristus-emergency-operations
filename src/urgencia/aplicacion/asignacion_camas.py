"""Application use case for resilient bed-system assignment calls (HU-05-01)."""

from dataclasses import dataclass

from urgencia.dominio.puertos import (
    ConectorCamas,
    ConflictoIntegridadError,
    EstadoIntentoCamas,
    IntentoAsignacionRegistro,
    Reloj,
    Repositorio,
    ResultadoAsignacionCamas,
)

_REINTENTABLES = frozenset(
    {
        EstadoIntentoCamas.TIMEOUT,
        EstadoIntentoCamas.ERROR_CONEXION,
        EstadoIntentoCamas.HTTP_503,
        EstadoIntentoCamas.HTTP_5XX,
    }
)


class ErrorAsignacionCamas(Exception):
    """Application error raised when a resilient assignment command cannot start."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


@dataclass(frozen=True, slots=True)
class ResultadoLlamadaResiliente:
    """Aggregate outcome of one resilient assignment command."""

    clave: str
    paciente_id: str
    episodio: int
    exito: bool
    box: str | None
    intentos: int
    ultimo_estado: EstadoIntentoCamas
    intentos_detalle: tuple[ResultadoAsignacionCamas, ...]


def ejecutar_llamadas_asignacion_resiliente(
    repositorio: Repositorio,
    conector: ConectorCamas,
    reloj: Reloj,
    paciente_id: str,
    episodio: int,
    clave: str,
    *,
    reintentos_max: int = 2,
) -> ResultadoLlamadaResiliente:
    """Call POST /asignar with a fixed clave, retrying transient failures outside write TX."""
    if repositorio.en_transaccion:
        raise ErrorAsignacionCamas(
            "transaccion_abierta",
            "Resilient bed assignment cannot run inside a write transaction",
        )
    if reintentos_max < 0:
        raise ValueError("reintentos_max must be >= 0")

    try:
        repositorio.ejecutar_en_transaccion(
            lambda tx: tx.asegurar_asignacion_box(
                clave, paciente_id, episodio, reloj.ahora()
            )
        )
    except ConflictoIntegridadError as exc:
        raise _error_desde_conflicto(exc, paciente_id, episodio) from exc

    max_intentos = 1 + reintentos_max
    detalle: list[ResultadoAsignacionCamas] = []
    ultimo = EstadoIntentoCamas.RESPUESTA_INVALIDA
    box: str | None = None
    existentes = repositorio.listar_intentos_asignacion(clave)
    numero = max((intento.numero_intento for intento in existentes), default=0)

    for _ in range(max_intentos):
        resultado = conector.asignar_box(paciente_id, clave)
        detalle.append(resultado)
        ultimo = resultado.estado
        box = resultado.box if resultado.estado is EstadoIntentoCamas.OK else None
        numero += 1

        repositorio.ejecutar_en_transaccion(
            lambda tx, intento=resultado, n=numero: tx.registrar_intento_asignacion(
                IntentoAsignacionRegistro(
                    clave=clave,
                    numero_intento=n,
                    resultado=intento.estado,
                    codigo_http=intento.codigo_http,
                    latencia_ms=intento.latencia_ms,
                    box=intento.box,
                    creado_en=reloj.ahora(),
                )
            )
        )

        if resultado.estado not in _REINTENTABLES:
            break

    exito = ultimo is EstadoIntentoCamas.OK and bool(box)
    return ResultadoLlamadaResiliente(
        clave=clave,
        paciente_id=paciente_id,
        episodio=episodio,
        exito=exito,
        box=box if exito else None,
        intentos=len(detalle),
        ultimo_estado=ultimo,
        intentos_detalle=tuple(detalle),
    )


def _error_desde_conflicto(
    exc: ConflictoIntegridadError, paciente_id: str, episodio: int
) -> ErrorAsignacionCamas:
    """Translate persistence integrity failures to stable application error codes."""
    codigo = exc.codigo or "conflicto_integridad"
    if codigo == "paciente_desconocido":
        mensaje = f"Cannot assign box: patient {paciente_id} is not persisted"
    elif codigo == "conflicto_episodio":
        mensaje = (
            f"Cannot assign box: episode {episodio} for {paciente_id} already has an assignment"
        )
    elif codigo == "conflicto_clave":
        mensaje = "Cannot assign box: clave already belongs to a different patient or episode"
    else:
        mensaje = str(exc)
    return ErrorAsignacionCamas(codigo, mensaje)
