"""Unit tests for the pure emergency episode state machine."""

from datetime import UTC, datetime

import pytest

from urgencia.dominio.estados import aplicar_evento
from urgencia.dominio.modelos import (
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    EventoDominio,
    MotivoRechazo,
    TipoEvento,
)


def _evento(
    event_id: str,
    tipo: str | TipoEvento,
    fecha_hora: datetime,
    paciente_id: str = "PAC-101",
    categoria: int | None = None,
    box: str | None = None,
) -> EventoDominio:
    return EventoDominio(
        event_id=event_id,
        paciente_id=paciente_id,
        tipo=tipo,
        fecha_hora=fecha_hora,
        categoria=categoria,
        box=box,
    )


def test_should_complete_full_episode_lifecycle_when_events_arrive_in_order() -> None:
    # Arrange
    t1 = datetime(2026, 12, 16, 10, 0)
    t2 = datetime(2026, 12, 16, 10, 5)
    t3 = datetime(2026, 12, 16, 10, 20)
    t4 = datetime(2026, 12, 16, 11, 0)

    # Act & Assert: llegada -> REGISTRADO
    r1 = aplicar_evento(None, _evento("EV-1", TipoEvento.LLEGADA, t1))
    assert r1.aceptado is True
    assert r1.episodio_nuevo is not None
    assert r1.episodio_nuevo.episodio == 1
    assert r1.episodio_nuevo.estado == EstadoEpisodio.REGISTRADO
    assert r1.episodio_nuevo.estado_box == EstadoBox.SIN_ASIGNAR
    assert r1.episodio_nuevo.llegada_en == t1
    assert r1.cambio_estado is not None
    assert r1.cambio_estado.episodio == 1
    assert r1.cambio_estado.desde == ""
    assert r1.cambio_estado.hasta == EstadoEpisodio.REGISTRADO
    assert r1.cambio_estado.ocurrido_en == t1
    assert r1.cambio_estado.registrado_en == t1
    assert r1.cambio_estado.causa_tipo == "evento"
    assert r1.cambio_estado.causa_id == "EV-1"

    # Act & Assert: triage -> EN_COLA
    r2 = aplicar_evento(r1.episodio_nuevo, _evento("EV-2", TipoEvento.TRIAGE, t2, categoria=3))
    assert r2.aceptado is True
    assert r2.episodio_nuevo is not None
    assert r2.episodio_nuevo.estado == EstadoEpisodio.EN_COLA
    assert r2.episodio_nuevo.categoria == 3
    assert r2.episodio_nuevo.triage_en == t2
    assert r2.episodio_nuevo.triage_event_id == "EV-2"
    assert r2.cambio_estado is not None
    assert r2.cambio_estado.episodio == 1
    assert r2.cambio_estado.desde == EstadoEpisodio.REGISTRADO
    assert r2.cambio_estado.hasta == EstadoEpisodio.EN_COLA
    assert r2.cambio_estado.ocurrido_en == t2
    assert r2.cambio_estado.registrado_en == t2
    assert r2.cambio_estado.causa_tipo == "evento"
    assert r2.cambio_estado.causa_id == "EV-2"

    # Act & Assert: inicio_atencion -> EN_ATENCION
    r3 = aplicar_evento(
        r2.episodio_nuevo, _evento("EV-3", TipoEvento.INICIO_ATENCION, t3, box="BOX-1")
    )
    assert r3.aceptado is True
    assert r3.episodio_nuevo is not None
    assert r3.episodio_nuevo.estado == EstadoEpisodio.EN_ATENCION
    assert r3.episodio_nuevo.atencion_en == t3
    assert r3.episodio_nuevo.box_evento == "BOX-1"

    # Act & Assert: alta -> CERRADO
    r4 = aplicar_evento(r3.episodio_nuevo, _evento("EV-4", TipoEvento.ALTA, t4))
    assert r4.aceptado is True
    assert r4.episodio_nuevo is not None
    assert r4.episodio_nuevo.estado == EstadoEpisodio.CERRADO
    assert r4.episodio_nuevo.cierre_en == t4
    assert r4.episodio_nuevo.tipo_cierre == TipoEvento.ALTA
    assert r4.episodio_nuevo.ultimo_evento_en == t4


def test_should_allow_direct_closure_from_en_cola_via_hospitalizacion() -> None:
    # Arrange
    t1 = datetime(2026, 12, 16, 10, 0)
    t2 = datetime(2026, 12, 16, 10, 5)
    t3 = datetime(2026, 12, 16, 10, 30)
    ep = aplicar_evento(None, _evento("EV-1", TipoEvento.LLEGADA, t1)).episodio_nuevo
    ep = aplicar_evento(ep, _evento("EV-2", TipoEvento.TRIAGE, t2, categoria=2)).episodio_nuevo

    # Act
    res = aplicar_evento(ep, _evento("EV-3", TipoEvento.HOSPITALIZACION, t3))

    # Assert
    assert res.aceptado is True
    assert res.episodio_nuevo is not None
    assert res.episodio_nuevo.estado == EstadoEpisodio.CERRADO
    assert res.episodio_nuevo.tipo_cierre == TipoEvento.HOSPITALIZACION
    assert res.episodio_nuevo.cierre_en == t3


def test_should_open_new_episode_on_reentry_after_closed_episode() -> None:
    # Arrange
    t1 = datetime(2026, 12, 16, 8, 0)
    t2 = datetime(2026, 12, 16, 8, 5)
    t3 = datetime(2026, 12, 16, 9, 0)
    t4 = datetime(2026, 12, 16, 12, 0)
    ep = aplicar_evento(None, _evento("EV-1", TipoEvento.LLEGADA, t1)).episodio_nuevo
    ep = aplicar_evento(ep, _evento("EV-2", TipoEvento.TRIAGE, t2, categoria=4)).episodio_nuevo
    ep = aplicar_evento(ep, _evento("EV-3", TipoEvento.ALTA, t3)).episodio_nuevo
    assert ep is not None

    # Act
    res = aplicar_evento(ep, _evento("EV-4", TipoEvento.LLEGADA, t4))

    # Assert
    assert res.aceptado is True
    assert res.episodio_nuevo is not None
    assert res.episodio_nuevo.episodio == 2
    assert res.episodio_nuevo.estado == EstadoEpisodio.REGISTRADO
    assert res.episodio_nuevo.categoria is None
    assert res.episodio_nuevo.triage_en is None
    assert res.episodio_nuevo.triage_event_id is None
    assert res.episodio_nuevo.cierre_en is None
    assert res.episodio_nuevo.tipo_cierre is None
    assert res.episodio_nuevo.escalada_a is None
    assert res.episodio_nuevo.estado_box == EstadoBox.SIN_ASIGNAR
    assert res.episodio_nuevo.box is None


@pytest.mark.parametrize(
    "tipo,categoria,box",
    [
        (TipoEvento.TRIAGE, 3, None),
        (TipoEvento.INICIO_ATENCION, None, "BOX-1"),
        (TipoEvento.ALTA, None, None),
        (TipoEvento.HOSPITALIZACION, None, None),
    ],
)
def test_should_reject_with_paciente_desconocido_when_no_episode_exists(
    tipo: TipoEvento,
    categoria: int | None,
    box: str | None,
) -> None:
    # Arrange
    ev = _evento("EV-9001", tipo, datetime(2026, 12, 16, 10, 0), categoria=categoria, box=box)

    # Act
    res = aplicar_evento(None, ev)

    # Assert
    assert res.aceptado is False
    assert res.motivo_codigo == MotivoRechazo.PACIENTE_DESCONOCIDO
    assert res.episodio_nuevo is None


@pytest.mark.parametrize(
    "estado_actual",
    [EstadoEpisodio.REGISTRADO, EstadoEpisodio.EN_COLA, EstadoEpisodio.EN_ATENCION],
)
def test_should_reject_with_llegada_repetida_when_episode_is_open(
    estado_actual: EstadoEpisodio,
) -> None:
    # Arrange
    ep = EpisodioPaciente(
        paciente_id="PAC-241",
        episodio=1,
        estado=estado_actual,
        llegada_en=datetime(2026, 12, 16, 9, 0),
        ultimo_evento_en=datetime(2026, 12, 16, 9, 0),
    )
    ev = _evento(
        "EV-0111",
        TipoEvento.LLEGADA,
        datetime(2026, 12, 16, 9, 30),
        paciente_id="PAC-241",
    )

    # Act
    res = aplicar_evento(ep, ev)

    # Assert
    assert res.aceptado is False
    assert res.motivo_codigo == MotivoRechazo.LLEGADA_REPETIDA
    assert res.episodio_nuevo is None


@pytest.mark.parametrize(
    "estado_actual,tipo,categoria,box",
    [
        (EstadoEpisodio.REGISTRADO, TipoEvento.INICIO_ATENCION, None, "BOX-1"),
        (EstadoEpisodio.REGISTRADO, TipoEvento.ALTA, None, None),
        (EstadoEpisodio.REGISTRADO, TipoEvento.HOSPITALIZACION, None, None),
        (EstadoEpisodio.EN_COLA, TipoEvento.TRIAGE, 2, None),
        (EstadoEpisodio.EN_ATENCION, TipoEvento.TRIAGE, 2, None),
        (EstadoEpisodio.EN_ATENCION, TipoEvento.INICIO_ATENCION, None, "BOX-2"),
        (EstadoEpisodio.CERRADO, TipoEvento.TRIAGE, 2, None),
        (EstadoEpisodio.CERRADO, TipoEvento.INICIO_ATENCION, None, "BOX-2"),
        (EstadoEpisodio.CERRADO, TipoEvento.ALTA, None, None),
    ],
)
def test_should_reject_with_transicion_invalida_for_disallowed_state_and_event(
    estado_actual: EstadoEpisodio,
    tipo: TipoEvento,
    categoria: int | None,
    box: str | None,
) -> None:
    # Arrange
    ep = EpisodioPaciente(
        paciente_id="PAC-101",
        episodio=1,
        estado=estado_actual,
        llegada_en=datetime(2026, 12, 16, 9, 0),
        ultimo_evento_en=datetime(2026, 12, 16, 9, 5),
    )
    ev = _evento("EV-BAD", tipo, datetime(2026, 12, 16, 9, 10), categoria=categoria, box=box)

    # Act
    res = aplicar_evento(ep, ev)

    # Assert
    assert res.aceptado is False
    assert res.motivo_codigo == MotivoRechazo.TRANSICION_INVALIDA
    assert res.episodio_nuevo is None


def test_should_reject_with_tiempo_no_monotonico_when_event_precedes_last_event() -> None:
    # Arrange
    ep = EpisodioPaciente(
        paciente_id="PAC-101",
        episodio=1,
        estado=EstadoEpisodio.REGISTRADO,
        llegada_en=datetime(2026, 12, 16, 10, 0),
        ultimo_evento_en=datetime(2026, 12, 16, 10, 0),
    )
    ev = _evento("EV-OLD", TipoEvento.TRIAGE, datetime(2026, 12, 16, 9, 59), categoria=3)

    # Act
    res = aplicar_evento(ep, ev)

    # Assert
    assert res.aceptado is False
    assert res.motivo_codigo == MotivoRechazo.TIEMPO_NO_MONOTONICO


@pytest.mark.parametrize(
    "tipo,fecha_hora,categoria,box",
    [
        ("desconocido", datetime(2026, 12, 16, 10, 0), None, None),
        (TipoEvento.TRIAGE, datetime(2026, 12, 16, 10, 0), None, None),
        (TipoEvento.TRIAGE, datetime(2026, 12, 16, 10, 0), 0, None),
        (TipoEvento.TRIAGE, datetime(2026, 12, 16, 10, 0), 6, None),
        (TipoEvento.INICIO_ATENCION, datetime(2026, 12, 16, 10, 0), None, None),
        (TipoEvento.INICIO_ATENCION, datetime(2026, 12, 16, 10, 0), None, "   "),
        (TipoEvento.LLEGADA, datetime(2026, 12, 16, 10, 0, tzinfo=UTC), None, None),
    ],
)
def test_should_reject_with_payload_invalido_for_invalid_event_fields(
    tipo: str | TipoEvento,
    fecha_hora: datetime,
    categoria: int | None,
    box: str | None,
) -> None:
    # Arrange
    ev = _evento("EV-INV", tipo, fecha_hora, categoria=categoria, box=box)

    # Act
    res = aplicar_evento(None, ev)

    # Assert
    assert res.aceptado is False
    assert res.motivo_codigo == MotivoRechazo.PAYLOAD_INVALIDO


def test_should_ignore_irrelevant_fields_on_valid_alta_event() -> None:
    # Arrange
    ep = EpisodioPaciente(
        paciente_id="PAC-101",
        episodio=1,
        estado=EstadoEpisodio.EN_COLA,
        categoria=3,
        llegada_en=datetime(2026, 12, 16, 10, 0),
        triage_en=datetime(2026, 12, 16, 10, 5),
        triage_event_id="EV-2",
        ultimo_evento_en=datetime(2026, 12, 16, 10, 5),
    )
    ev = _evento("EV-3", TipoEvento.ALTA, datetime(2026, 12, 16, 10, 30), categoria=5)

    # Act
    res = aplicar_evento(ep, ev)

    # Assert
    assert res.aceptado is True
    assert res.episodio_nuevo is not None
    assert res.episodio_nuevo.estado == EstadoEpisodio.CERRADO


def test_should_reject_reentry_with_tiempo_no_monotonico_when_preceding_cierre() -> None:
    # Arrange
    ep_cerrado = EpisodioPaciente(
        paciente_id="PAC-101",
        episodio=1,
        estado=EstadoEpisodio.CERRADO,
        llegada_en=datetime(2026, 12, 16, 8, 0),
        cierre_en=datetime(2026, 12, 16, 9, 0),
        tipo_cierre=TipoEvento.ALTA,
        ultimo_evento_en=datetime(2026, 12, 16, 9, 0),
    )
    ev = _evento("EV-RE", TipoEvento.LLEGADA, datetime(2026, 12, 16, 8, 59))

    # Act
    res = aplicar_evento(ep_cerrado, ev)

    # Assert
    assert res.aceptado is False
    assert res.motivo_codigo == MotivoRechazo.TIEMPO_NO_MONOTONICO


@pytest.mark.parametrize("event_id,paciente_id", [("", "PAC-1"), ("EV-1", "   ")])
def test_should_reject_empty_identifiers_as_payload_invalido(
    event_id: str,
    paciente_id: str,
) -> None:
    # Arrange
    ev = _evento(
        event_id,
        TipoEvento.LLEGADA,
        datetime(2026, 12, 16, 10, 0),
        paciente_id=paciente_id,
    )

    # Act
    res = aplicar_evento(None, ev)

    # Assert
    assert res.aceptado is False
    assert res.motivo_codigo == MotivoRechazo.PAYLOAD_INVALIDO
