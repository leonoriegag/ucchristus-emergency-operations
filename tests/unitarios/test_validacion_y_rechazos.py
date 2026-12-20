"""Unit tests for HU-01-02 domain validation, rejection codes, and precedence."""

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


def _ep(
    estado: EstadoEpisodio,
    ultimo: datetime = datetime(2026, 12, 16, 10, 0),
    episodio: int = 1,
    categoria: int | None = None,
) -> EpisodioPaciente:
    return EpisodioPaciente(
        paciente_id="PAC-200",
        episodio=episodio,
        estado=estado,
        categoria=categoria,
        llegada_en=datetime(2026, 12, 16, 9, 50),
        triage_en=datetime(2026, 12, 16, 9, 55) if categoria is not None else None,
        triage_event_id="EV-TRI" if categoria is not None else None,
        ultimo_evento_en=ultimo,
        estado_box=EstadoBox.SIN_ASIGNAR,
    )


@pytest.mark.parametrize(
    ("evento", "expected_code"),
    [
        (
            EventoDominio(
                event_id=" ",
                paciente_id="PAC-200",
                tipo=TipoEvento.LLEGADA,
                fecha_hora=datetime(2026, 12, 16, 10, 0),
            ),
            MotivoRechazo.PAYLOAD_INVALIDO,
        ),
        (
            EventoDominio(
                event_id="EV-1",
                paciente_id="PAC-200",
                tipo=TipoEvento.LLEGADA,
                fecha_hora=datetime(2026, 12, 16, 10, 0, tzinfo=UTC),
            ),
            MotivoRechazo.PAYLOAD_INVALIDO,
        ),
        (
            EventoDominio(
                event_id="EV-2",
                paciente_id="PAC-200",
                tipo="desconocido",
                fecha_hora=datetime(2026, 12, 16, 10, 0),
            ),
            MotivoRechazo.PAYLOAD_INVALIDO,
        ),
        (
            EventoDominio(
                event_id="EV-3",
                paciente_id="PAC-200",
                tipo=TipoEvento.TRIAGE,
                fecha_hora=datetime(2026, 12, 16, 10, 0),
                categoria=0,
            ),
            MotivoRechazo.PAYLOAD_INVALIDO,
        ),
        (
            EventoDominio(
                event_id="EV-4",
                paciente_id="PAC-200",
                tipo=TipoEvento.TRIAGE,
                fecha_hora=datetime(2026, 12, 16, 10, 0),
                categoria=6,
            ),
            MotivoRechazo.PAYLOAD_INVALIDO,
        ),
        (
            EventoDominio(
                event_id="EV-5",
                paciente_id="PAC-200",
                tipo=TipoEvento.TRIAGE,
                fecha_hora=datetime(2026, 12, 16, 10, 0),
                categoria=True,  # type: ignore[arg-type]
            ),
            MotivoRechazo.PAYLOAD_INVALIDO,
        ),
        (
            EventoDominio(
                event_id="EV-6",
                paciente_id="PAC-200",
                tipo=TipoEvento.INICIO_ATENCION,
                fecha_hora=datetime(2026, 12, 16, 10, 0),
                box="   ",
            ),
            MotivoRechazo.PAYLOAD_INVALIDO,
        ),
    ],
)
def test_should_reject_invalid_payloads_with_payload_invalido(
    evento: EventoDominio,
    expected_code: MotivoRechazo,
) -> None:
    res = aplicar_evento(_ep(EstadoEpisodio.REGISTRADO), evento)
    assert res.aceptado is False
    assert res.motivo_codigo is expected_code
    assert res.episodio_nuevo is None
    assert res.cambio_estado is None


@pytest.mark.parametrize(
    "tipo",
    [
        TipoEvento.TRIAGE,
        TipoEvento.INICIO_ATENCION,
        TipoEvento.ALTA,
        TipoEvento.HOSPITALIZACION,
    ],
)
def test_should_reject_non_arrival_for_unknown_patient(tipo: TipoEvento) -> None:
    ev = EventoDominio(
        event_id="EV-UNK",
        paciente_id="PAC-NEW",
        tipo=tipo,
        fecha_hora=datetime(2026, 12, 16, 10, 0),
        categoria=3 if tipo is TipoEvento.TRIAGE else None,
        box="BOX-1" if tipo is TipoEvento.INICIO_ATENCION else None,
    )
    res = aplicar_evento(None, ev)
    assert res.aceptado is False
    assert res.motivo_codigo is MotivoRechazo.PACIENTE_DESCONOCIDO
    assert res.episodio_nuevo is None


@pytest.mark.parametrize(
    "estado",
    [EstadoEpisodio.REGISTRADO, EstadoEpisodio.EN_COLA, EstadoEpisodio.EN_ATENCION],
)
def test_should_reject_repeated_llegada_when_episode_is_open(estado: EstadoEpisodio) -> None:
    ev = EventoDominio(
        event_id="EV-REP",
        paciente_id="PAC-200",
        tipo=TipoEvento.LLEGADA,
        fecha_hora=datetime(2026, 12, 16, 10, 5),
    )
    res = aplicar_evento(_ep(estado), ev)
    assert res.aceptado is False
    assert res.motivo_codigo is MotivoRechazo.LLEGADA_REPETIDA


def test_should_reject_non_monotonic_timestamp_before_transition_check() -> None:
    ev = EventoDominio(
        event_id="EV-OLD",
        paciente_id="PAC-200",
        tipo=TipoEvento.INICIO_ATENCION,
        fecha_hora=datetime(2026, 12, 16, 9, 59),
        box="BOX-1",
    )
    res = aplicar_evento(_ep(EstadoEpisodio.REGISTRADO, ultimo=datetime(2026, 12, 16, 10, 0)), ev)
    assert res.aceptado is False
    assert res.motivo_codigo is MotivoRechazo.TIEMPO_NO_MONOTONICO


@pytest.mark.parametrize(
    ("estado", "tipo"),
    [
        (EstadoEpisodio.REGISTRADO, TipoEvento.INICIO_ATENCION),
        (EstadoEpisodio.REGISTRADO, TipoEvento.ALTA),
        (EstadoEpisodio.EN_COLA, TipoEvento.TRIAGE),
        (EstadoEpisodio.EN_ATENCION, TipoEvento.TRIAGE),
        (EstadoEpisodio.EN_ATENCION, TipoEvento.INICIO_ATENCION),
        (EstadoEpisodio.CERRADO, TipoEvento.TRIAGE),
        (EstadoEpisodio.CERRADO, TipoEvento.INICIO_ATENCION),
        (EstadoEpisodio.CERRADO, TipoEvento.ALTA),
        (EstadoEpisodio.CERRADO, TipoEvento.HOSPITALIZACION),
    ],
)
def test_should_reject_invalid_state_transitions(estado: EstadoEpisodio, tipo: TipoEvento) -> None:
    ev = EventoDominio(
        event_id="EV-BAD-TR",
        paciente_id="PAC-200",
        tipo=tipo,
        fecha_hora=datetime(2026, 12, 16, 10, 5),
        categoria=2 if tipo is TipoEvento.TRIAGE else None,
        box="BOX-1" if tipo is TipoEvento.INICIO_ATENCION else None,
    )
    cat = 3 if estado is not EstadoEpisodio.REGISTRADO else None
    res = aplicar_evento(_ep(estado, categoria=cat), ev)
    assert res.aceptado is False
    assert res.motivo_codigo is MotivoRechazo.TRANSICION_INVALIDA


def test_should_prioritize_llegada_repetida_over_tiempo_no_monotonico() -> None:
    ev = EventoDominio(
        event_id="EV-REP-OLD",
        paciente_id="PAC-200",
        tipo=TipoEvento.LLEGADA,
        fecha_hora=datetime(2026, 12, 16, 9, 50),
    )
    res = aplicar_evento(_ep(EstadoEpisodio.REGISTRADO, ultimo=datetime(2026, 12, 16, 10, 0)), ev)
    assert res.aceptado is False
    assert res.motivo_codigo is MotivoRechazo.LLEGADA_REPETIDA


def test_should_allow_reentry_llegada_after_cerrado_and_increment_episodio() -> None:
    ev = EventoDominio(
        event_id="EV-REENTRY",
        paciente_id="PAC-200",
        tipo=TipoEvento.LLEGADA,
        fecha_hora=datetime(2026, 12, 16, 12, 0),
    )
    res = aplicar_evento(_ep(EstadoEpisodio.CERRADO, episodio=2, categoria=3), ev)
    assert res.aceptado is True
    assert res.episodio_nuevo is not None
    assert res.episodio_nuevo.episodio == 3
    assert res.episodio_nuevo.estado is EstadoEpisodio.REGISTRADO
