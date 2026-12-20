"""Orchestrate one box assignment: select, reserve, call, and close (HU-05-02)."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from urgencia.aplicacion.asignacion_camas import (
    ErrorAsignacionCamas,
    ResultadoLlamadaResiliente,
    ejecutar_llamadas_asignacion_resiliente,
)
from urgencia.dominio.modelos import (
    AlertaDominio,
    CambioEstadoDominio,
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    TiemposObjetivo,
)
from urgencia.dominio.puertos import (
    AsignacionBoxRegistro,
    ConectorCamas,
    ConflictoIntegridadError,
    Reloj,
    Repositorio,
)
from urgencia.dominio.reglas import clave_asignacion_box, ordenar_cola


class ErrorAsignarBox(Exception):
    """Application error for a box-assignment command that cannot finish."""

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
class ResultadoAsignarBox:
    """Closed or idempotent outcome of one assignment command."""

    estado: str
    paciente_id: str
    clave: str
    box: str | None
    intentos: int
    ultimo_error: str | None
    creado: bool = False


@dataclass(frozen=True, slots=True)
class _Reserva:
    """Episode claimed for a bed call, or an already stored assignment."""

    episodio: EpisodioPaciente
    clave: str
    idempotente: ResultadoAsignarBox | None = None


@dataclass(frozen=True, slots=True)
class _Cierre:
    """Close-transaction outcome. Annulment is raised after the commit."""

    resultado: ResultadoAsignarBox | None
    anulado: bool
    paciente_id: str
    clave: str


def _cierre_anulado(paciente_id: str, clave: str) -> _Cierre:
    return _Cierre(resultado=None, anulado=True, paciente_id=paciente_id, clave=clave)


def _cierre_ok(resultado: ResultadoAsignarBox) -> _Cierre:
    return _Cierre(
        resultado=resultado,
        anulado=False,
        paciente_id=resultado.paciente_id,
        clave=resultado.clave,
    )


def asignar_box(
    repositorio: Repositorio,
    conector: ConectorCamas,
    reloj: Reloj,
    tiempos_objetivo: TiemposObjetivo,
    *,
    paciente_id: str | None = None,
    reintentos_max: int = 2,
    ttl_seg: int = 30,
) -> ResultadoAsignarBox:
    """Select at most one episode, call the bed system, and close box state."""
    reserva = repositorio.ejecutar_en_transaccion(
        lambda tx: _reservar(
            tx,
            reloj,
            tiempos_objetivo,
            paciente_id=paciente_id,
            ttl_seg=ttl_seg,
        )
    )
    if reserva.idempotente is not None:
        return reserva.idempotente

    try:
        llamada = ejecutar_llamadas_asignacion_resiliente(
            repositorio,
            conector,
            reloj,
            reserva.episodio.paciente_id,
            reserva.episodio.episodio,
            reserva.clave,
            reintentos_max=reintentos_max,
        )
    except ErrorAsignacionCamas as exc:
        raise ErrorAsignarBox(exc.codigo, exc.mensaje) from exc

    try:
        cierre = repositorio.ejecutar_en_transaccion(
            lambda tx: _cerrar(tx, reloj, reserva.clave, llamada)
        )
    except ConflictoIntegridadError as exc:
        if not _es_conflicto_box_activo(exc):
            raise ErrorAsignarBox(
                exc.codigo or "conflicto_integridad",
                str(exc),
                {"paciente_id": reserva.episodio.paciente_id, "clave": reserva.clave},
            ) from exc
        cierre = repositorio.ejecutar_en_transaccion(
            lambda tx: _forzar_box_ocupado(tx, reloj, reserva.clave, llamada)
        )
    if cierre.anulado or cierre.resultado is None:
        raise ErrorAsignarBox(
            "episodio_ya_no_en_cola",
            f"Episode for {cierre.paciente_id} left the queue during box assignment",
            {"paciente_id": cierre.paciente_id, "clave": cierre.clave},
        )
    return cierre.resultado


def _reservar(
    tx: Repositorio,
    reloj: Reloj,
    tiempos_objetivo: TiemposObjetivo,
    *,
    paciente_id: str | None,
    ttl_seg: int,
) -> _Reserva:
    """Pick one eligible episode and claim it, or return a stored assignment."""
    if paciente_id is not None:
        episodio = tx.obtener_episodio(paciente_id)
        if episodio is None:
            raise ErrorAsignarBox(
                "paciente_desconocido",
                f"Patient {paciente_id} is not persisted",
                {"paciente_id": paciente_id},
            )
        if episodio.estado is not EstadoEpisodio.EN_COLA or not episodio.triage_event_id:
            raise ErrorAsignarBox(
                "paciente_no_en_cola",
                f"Patient {paciente_id} is not an eligible waiting episode",
                {"paciente_id": paciente_id},
            )
        clave = clave_asignacion_box(paciente_id, episodio.triage_event_id)
        if _ya_asignado(episodio):
            fila = tx.obtener_asignacion_box(clave)
            return _Reserva(
                episodio=episodio,
                clave=clave,
                idempotente=ResultadoAsignarBox(
                    estado="asignado",
                    paciente_id=paciente_id,
                    clave=clave,
                    box=episodio.box,
                    intentos=fila.total_intentos if fila is not None else 0,
                    ultimo_error=None,
                ),
            )
        if _bloqueo_fresco(tx, clave, reloj, ttl_seg):
            raise ErrorAsignarBox(
                "asignacion_en_curso",
                f"Assignment for {paciente_id} is already in progress",
                {"paciente_id": paciente_id, "clave": clave},
            )
        elegido = episodio
    else:
        elegido = _primero_elegible(tx, reloj, tiempos_objetivo, ttl_seg)
        if elegido is None or elegido.triage_event_id is None:
            raise ErrorAsignarBox(
                "sin_elegible",
                "No eligible waiting episode can be assigned a box",
            )
        clave = clave_asignacion_box(elegido.paciente_id, elegido.triage_event_id)

    try:
        tx.reclamar_asignacion_box(clave, elegido.paciente_id, elegido.episodio, reloj.ahora())
    except ConflictoIntegridadError as exc:
        raise ErrorAsignarBox(
            exc.codigo or "conflicto_integridad",
            str(exc),
            {"paciente_id": elegido.paciente_id, "clave": clave},
        ) from exc
    return _Reserva(episodio=elegido, clave=clave)


def _primero_elegible(
    tx: Repositorio,
    reloj: Reloj,
    tiempos_objetivo: TiemposObjetivo,
    ttl_seg: int,
) -> EpisodioPaciente | None:
    """Return the first queue episode that can be claimed."""
    referencia = _referencia(tx, reloj)
    por_id = {ep.paciente_id: ep for ep in tx.listar_episodios_en_cola()}
    for entrada in ordenar_cola(por_id.values(), referencia, tiempos_objetivo):
        episodio = por_id[entrada.paciente_id]
        if episodio.triage_event_id is None:
            continue
        if episodio.estado_box not in (EstadoBox.SIN_ASIGNAR, EstadoBox.PENDIENTE_DE_BOX):
            continue
        clave = clave_asignacion_box(episodio.paciente_id, episodio.triage_event_id)
        if _bloqueo_fresco(tx, clave, reloj, ttl_seg):
            continue
        return episodio
    return None


def _ya_asignado(episodio: EpisodioPaciente) -> bool:
    return episodio.estado_box is EstadoBox.BOX_ASIGNADO and bool(episodio.box)


def _bloqueo_fresco(tx: Repositorio, clave: str, reloj: Reloj, ttl_seg: int) -> bool:
    fila = tx.obtener_asignacion_box(clave)
    if fila is None or fila.estado != "EN_CURSO" or fila.en_curso_desde is None:
        return False
    return reloj.ahora() - fila.en_curso_desde < timedelta(seconds=ttl_seg)


def _referencia(tx: Repositorio, reloj: Reloj) -> datetime:
    operativo = reloj.ahora().replace(second=0, microsecond=0)
    dominio = tx.obtener_reloj_dominio()
    if dominio is None or operativo >= dominio:
        return operativo
    return dominio


def _cerrar(
    tx: Repositorio,
    reloj: Reloj,
    clave: str,
    llamada: ResultadoLlamadaResiliente,
) -> _Cierre:
    """Persist the bed-call outcome without moving the domain clock."""
    episodio = tx.obtener_episodio(llamada.paciente_id)
    fila = tx.obtener_asignacion_box(clave)
    if episodio is None or fila is None:
        raise ErrorAsignarBox("error_interno", f"Assignment {clave} disappeared before close")
    minuto = reloj.ahora().replace(second=0, microsecond=0)
    if episodio.estado is not EstadoEpisodio.EN_COLA:
        tx.actualizar_cierre_asignacion(clave, "ANULADA", fila.box, fila.ultimo_error)
        return _cierre_anulado(episodio.paciente_id, clave)
    if llamada.exito and llamada.box:
        if fila.box and fila.box != llamada.box:
            return _cerrar_inconsistencia(tx, episodio, fila, llamada, clave, minuto)
        if fila.box is None:
            ocupante = tx.buscar_box_activo(llamada.box)
            if ocupante is not None and ocupante.clave != clave:
                return _cerrar_box_ocupado(
                    tx, episodio, fila, llamada, clave, minuto, ocupante
                )
        return _cerrar_exito(tx, episodio, fila, llamada, clave, minuto)
    return _cerrar_pendiente(tx, episodio, fila, llamada, clave, minuto)


def _es_conflicto_box_activo(exc: ConflictoIntegridadError) -> bool:
    """True when SQLite rejected a second active holder of one box label."""
    mensaje = str(exc).lower()
    return "asignacion_box.box" in mensaje and "paciente_id" not in mensaje


def _forzar_box_ocupado(
    tx: Repositorio,
    reloj: Reloj,
    clave: str,
    llamada: ResultadoLlamadaResiliente,
) -> _Cierre:
    """Write the occupied-label close after a rolled-back confirming update."""
    episodio = tx.obtener_episodio(llamada.paciente_id)
    fila = tx.obtener_asignacion_box(clave)
    if episodio is None or fila is None or not llamada.box:
        raise ErrorAsignarBox("error_interno", f"Assignment {clave} disappeared before close")
    minuto = reloj.ahora().replace(second=0, microsecond=0)
    if episodio.estado is not EstadoEpisodio.EN_COLA:
        tx.actualizar_cierre_asignacion(clave, "ANULADA", fila.box, fila.ultimo_error)
        return _cierre_anulado(episodio.paciente_id, clave)
    if fila.box is not None:
        raise ErrorAsignarBox(
            "conflicto_integridad",
            f"Stored box for {clave} conflicts with another active assignment",
            {"paciente_id": episodio.paciente_id, "clave": clave},
        )
    ocupante = tx.buscar_box_activo(llamada.box)
    if ocupante is not None and ocupante.clave == clave:
        ocupante = None
    return _cerrar_box_ocupado(tx, episodio, fila, llamada, clave, minuto, ocupante)


def _cerrar_box_ocupado(
    tx: Repositorio,
    episodio: EpisodioPaciente,
    fila: AsignacionBoxRegistro,
    llamada: ResultadoLlamadaResiliente,
    clave: str,
    minuto: datetime,
    ocupante: AsignacionBoxRegistro | None,
) -> _Cierre:
    """Leave the claimant pending and record the active holder on the alert."""
    tx.actualizar_cierre_asignacion(clave, "PENDIENTE_DE_BOX", None, "box_ocupado")
    _aplicar_paciente(
        tx,
        episodio,
        EstadoBox.PENDIENTE_DE_BOX,
        None,
        clave,
        minuto,
        ultimo_error="box_ocupado",
    )
    tx.registrar_alerta(
        AlertaDominio(
            tipo="inconsistencia_camas",
            emitida_en=minuto,
            desde_en=minuto,
            clave_dedup=f"inconsistencia_camas:{clave}:box_ocupado:{llamada.box}",
            paciente_id=episodio.paciente_id,
            episodio=episodio.episodio,
            datos={
                "clave": clave,
                "box": llamada.box,
                "paciente_id_ocupante": None if ocupante is None else ocupante.paciente_id,
                "episodio_ocupante": None if ocupante is None else ocupante.episodio,
            },
        )
    )
    return _cierre_ok(
        _resultado_cierre(tx, episodio, clave, None, "box_ocupado", "pendiente_de_box", False, fila)
    )


def _cerrar_inconsistencia(
    tx: Repositorio,
    episodio: EpisodioPaciente,
    fila: AsignacionBoxRegistro,
    llamada: ResultadoLlamadaResiliente,
    clave: str,
    minuto: datetime,
) -> _Cierre:
    box_guardado = fila.box
    tx.actualizar_cierre_asignacion(clave, "BOX_ASIGNADO", box_guardado, None)
    _aplicar_paciente(tx, episodio, EstadoBox.BOX_ASIGNADO, box_guardado, clave, minuto)
    tx.registrar_alerta(
        AlertaDominio(
            tipo="inconsistencia_camas",
            emitida_en=minuto,
            desde_en=minuto,
            clave_dedup=f"inconsistencia_camas:{clave}:{llamada.box}",
            paciente_id=episodio.paciente_id,
            episodio=episodio.episodio,
            datos={"clave": clave, "box_devuelto": llamada.box, "box": box_guardado},
        )
    )
    return _cierre_ok(
        _resultado_cierre(tx, episodio, clave, box_guardado, None, "asignado", False, fila)
    )


def _cerrar_exito(
    tx: Repositorio,
    episodio: EpisodioPaciente,
    fila: AsignacionBoxRegistro,
    llamada: ResultadoLlamadaResiliente,
    clave: str,
    minuto: datetime,
) -> _Cierre:
    tx.actualizar_cierre_asignacion(clave, "BOX_ASIGNADO", llamada.box, None)
    _aplicar_paciente(tx, episodio, EstadoBox.BOX_ASIGNADO, llamada.box, clave, minuto)
    return _cierre_ok(
        _resultado_cierre(
            tx,
            episodio,
            clave,
            llamada.box,
            None,
            "asignado",
            fila.box is None,
            fila,
        )
    )


def _cerrar_pendiente(
    tx: Repositorio,
    episodio: EpisodioPaciente,
    fila: AsignacionBoxRegistro,
    llamada: ResultadoLlamadaResiliente,
    clave: str,
    minuto: datetime,
) -> _Cierre:
    ultimo = llamada.ultimo_estado.value
    tx.actualizar_cierre_asignacion(clave, "PENDIENTE_DE_BOX", fila.box, ultimo)
    _aplicar_paciente(
        tx,
        episodio,
        EstadoBox.PENDIENTE_DE_BOX,
        episodio.box,
        clave,
        minuto,
        ultimo_error=ultimo,
    )
    tx.registrar_alerta(
        AlertaDominio(
            tipo="pendiente_de_box",
            emitida_en=minuto,
            desde_en=minuto,
            clave_dedup=f"pendiente_de_box:{episodio.paciente_id}:{episodio.episodio}",
            paciente_id=episodio.paciente_id,
            episodio=episodio.episodio,
            datos={
                "clave": clave,
                "ultimo_error": ultimo,
                "intentos": fila.total_intentos,
            },
        )
    )
    return _cierre_ok(
        _resultado_cierre(tx, episodio, clave, None, ultimo, "pendiente_de_box", False, fila)
    )


def _resultado_cierre(
    tx: Repositorio,
    episodio: EpisodioPaciente,
    clave: str,
    box: str | None,
    ultimo_error: str | None,
    estado: str,
    creado: bool,
    fila: AsignacionBoxRegistro,
) -> ResultadoAsignarBox:
    cerrada = tx.obtener_asignacion_box(clave)
    intentos = cerrada.total_intentos if cerrada is not None else fila.total_intentos
    return ResultadoAsignarBox(
        estado=estado,
        paciente_id=episodio.paciente_id,
        clave=clave,
        box=box,
        intentos=intentos,
        ultimo_error=ultimo_error,
        creado=creado,
    )


def _aplicar_paciente(
    tx: Repositorio,
    episodio: EpisodioPaciente,
    estado_box: EstadoBox,
    box: str | None,
    clave: str,
    minuto: datetime,
    *,
    ultimo_error: str | None = None,
) -> None:
    """Update box fields and append a box audit row only when the state changes."""
    cambio: CambioEstadoDominio | None = None
    if episodio.estado_box is not estado_box:
        detalle = clave if ultimo_error is None else f"{clave} {ultimo_error}"
        cambio = CambioEstadoDominio(
            paciente_id=episodio.paciente_id,
            episodio=episodio.episodio,
            tipo="box",
            desde=episodio.estado_box.value,
            hasta=estado_box.value,
            ocurrido_en=minuto,
            registrado_en=minuto,
            causa_tipo="comando",
            causa_id=clave,
            detalle=detalle,
        )
    tx.guardar_episodio(replace(episodio, estado_box=estado_box, box=box), cambio)
