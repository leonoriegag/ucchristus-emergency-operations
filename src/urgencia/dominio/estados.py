"""Pure deterministic episode lifecycle state machine."""

from dataclasses import replace

from urgencia.dominio.modelos import (
    CambioEstadoDominio,
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    EventoDominio,
    MotivoRechazo,
    ResultadoTransicion,
    TipoEvento,
)

_TRANSICIONES_VALIDAS: dict[tuple[EstadoEpisodio, TipoEvento], EstadoEpisodio] = {
    (EstadoEpisodio.REGISTRADO, TipoEvento.TRIAGE): EstadoEpisodio.EN_COLA,
    (EstadoEpisodio.EN_COLA, TipoEvento.INICIO_ATENCION): EstadoEpisodio.EN_ATENCION,
    (EstadoEpisodio.EN_COLA, TipoEvento.ALTA): EstadoEpisodio.CERRADO,
    (EstadoEpisodio.EN_COLA, TipoEvento.HOSPITALIZACION): EstadoEpisodio.CERRADO,
    (EstadoEpisodio.EN_ATENCION, TipoEvento.ALTA): EstadoEpisodio.CERRADO,
    (EstadoEpisodio.EN_ATENCION, TipoEvento.HOSPITALIZACION): EstadoEpisodio.CERRADO,
}


def _validar_payload(evento: EventoDominio) -> tuple[TipoEvento | None, str | None]:
    """Validate event type, naive timestamp, and type-specific required fields."""
    if not evento.event_id.strip() or not evento.paciente_id.strip():
        return None, "event_id and paciente_id are required"

    if evento.fecha_hora.tzinfo is not None:
        return None, "fecha_hora must be a naive local datetime"

    try:
        tipo = TipoEvento(evento.tipo)
    except ValueError:
        return None, f"Unsupported event type: {evento.tipo}"

    if tipo is TipoEvento.TRIAGE:
        cat = evento.categoria
        if isinstance(cat, bool) or not isinstance(cat, int) or cat < 1 or cat > 5:
            return None, "triage requires integer categoria between 1 and 5"

    if tipo is TipoEvento.INICIO_ATENCION:
        if not isinstance(evento.box, str) or not evento.box.strip():
            return None, "inicio_atencion requires a non-empty box"

    return tipo, None


def _rechazar(motivo: MotivoRechazo, detalle: str) -> ResultadoTransicion:
    return ResultadoTransicion(aceptado=False, motivo_codigo=motivo, detalle=detalle)


def _construir_episodio_nuevo(
    episodio_actual: EpisodioPaciente | None,
    evento: EventoDominio,
    tipo: TipoEvento,
    nuevo_estado: EstadoEpisodio,
) -> EpisodioPaciente:
    """Create the next immutable EpisodioPaciente snapshot for an accepted transition."""
    if tipo is TipoEvento.LLEGADA:
        numero_episodio = 1 if episodio_actual is None else episodio_actual.episodio + 1
        return EpisodioPaciente(
            paciente_id=evento.paciente_id,
            episodio=numero_episodio,
            estado=EstadoEpisodio.REGISTRADO,
            llegada_en=evento.fecha_hora,
            ultimo_evento_en=evento.fecha_hora,
            estado_box=EstadoBox.SIN_ASIGNAR,
        )

    assert episodio_actual is not None
    if tipo is TipoEvento.TRIAGE:
        return replace(
            episodio_actual,
            estado=nuevo_estado,
            categoria=evento.categoria,
            triage_en=evento.fecha_hora,
            triage_event_id=evento.event_id,
            ultimo_evento_en=evento.fecha_hora,
        )

    if tipo is TipoEvento.INICIO_ATENCION:
        return replace(
            episodio_actual,
            estado=nuevo_estado,
            atencion_en=evento.fecha_hora,
            box_evento=evento.box.strip() if evento.box else None,
            ultimo_evento_en=evento.fecha_hora,
        )

    return replace(
        episodio_actual,
        estado=nuevo_estado,
        cierre_en=evento.fecha_hora,
        tipo_cierre=tipo,
        ultimo_evento_en=evento.fecha_hora,
    )


def aplicar_evento(
    episodio_actual: EpisodioPaciente | None,
    evento: EventoDominio,
) -> ResultadoTransicion:
    """Validate and apply an event against the patient's current episode state."""
    tipo, error_payload = _validar_payload(evento)
    if error_payload is not None or tipo is None:
        return _rechazar(MotivoRechazo.PAYLOAD_INVALIDO, error_payload or "invalid payload")

    if episodio_actual is None:
        if tipo is not TipoEvento.LLEGADA:
            return _rechazar(
                MotivoRechazo.PACIENTE_DESCONOCIDO,
                f"Patient {evento.paciente_id} has no prior episode for {tipo}",
            )
        nuevo_episodio = _construir_episodio_nuevo(None, evento, tipo, EstadoEpisodio.REGISTRADO)
        return ResultadoTransicion(
            aceptado=True,
            episodio_nuevo=nuevo_episodio,
            cambio_estado=CambioEstadoDominio(
                paciente_id=nuevo_episodio.paciente_id,
                episodio=nuevo_episodio.episodio,
                tipo="transicion",
                desde="",
                hasta=EstadoEpisodio.REGISTRADO,
                ocurrido_en=evento.fecha_hora,
                registrado_en=evento.fecha_hora,
                causa_tipo="evento",
                causa_id=evento.event_id,
            ),
        )

    if tipo is TipoEvento.LLEGADA and episodio_actual.estado is not EstadoEpisodio.CERRADO:
        return _rechazar(
            MotivoRechazo.LLEGADA_REPETIDA,
            f"Patient {evento.paciente_id} already has an open episode in {episodio_actual.estado}",
        )

    if evento.fecha_hora < episodio_actual.ultimo_evento_en:
        ev_iso = evento.fecha_hora.isoformat(timespec="minutes")
        ult_iso = episodio_actual.ultimo_evento_en.isoformat(timespec="minutes")
        return _rechazar(
            MotivoRechazo.TIEMPO_NO_MONOTONICO,
            f"Event timestamp {ev_iso} precedes last accepted event {ult_iso}",
        )

    if tipo is TipoEvento.LLEGADA and episodio_actual.estado is EstadoEpisodio.CERRADO:
        nuevo_estado = EstadoEpisodio.REGISTRADO
    else:
        estado_destino = _TRANSICIONES_VALIDAS.get((episodio_actual.estado, tipo))
        if estado_destino is None:
            return _rechazar(
                MotivoRechazo.TRANSICION_INVALIDA,
                f"Event {tipo} is not valid from state {episodio_actual.estado}",
            )
        nuevo_estado = estado_destino

    nuevo_episodio = _construir_episodio_nuevo(episodio_actual, evento, tipo, nuevo_estado)
    desde = "" if tipo is TipoEvento.LLEGADA else str(episodio_actual.estado)
    return ResultadoTransicion(
        aceptado=True,
        episodio_nuevo=nuevo_episodio,
        cambio_estado=CambioEstadoDominio(
            paciente_id=nuevo_episodio.paciente_id,
            episodio=nuevo_episodio.episodio,
            tipo="transicion",
            desde=desde,
            hasta=str(nuevo_estado),
            ocurrido_en=evento.fecha_hora,
            registrado_en=evento.fecha_hora,
            causa_tipo="evento",
            causa_id=evento.event_id,
        ),
    )
