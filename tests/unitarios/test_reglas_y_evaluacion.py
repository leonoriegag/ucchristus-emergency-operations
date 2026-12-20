"""Unit tests for clinical rules (R2, R3, R4, R5, R7) and pure temporal evaluation."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from urgencia.dominio import (
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    TiemposObjetivo,
    calcular_espera_min,
    clave_asignacion_box,
    contar_c3_efectivos,
    evaluar_estado_temporal,
    formatear_motivo_escalamiento,
    ordenar_cola,
)


def _en_cola(
    paciente_id: str,
    categoria: int,
    triage_en: datetime,
    *,
    episodio: int = 1,
    escalada_a: int | None = None,
    estado_box: EstadoBox = EstadoBox.SIN_ASIGNAR,
    box: str | None = None,
) -> EpisodioPaciente:
    return EpisodioPaciente(
        paciente_id=paciente_id,
        episodio=episodio,
        estado=EstadoEpisodio.EN_COLA,
        categoria=categoria,
        llegada_en=triage_en,
        triage_en=triage_en,
        triage_event_id=f"EV-TR-{paciente_id}",
        ultimo_evento_en=triage_en,
        escalada_a=escalada_a,
        estado_box=estado_box,
        box=box,
    )


def test_should_build_deterministic_box_idempotency_key() -> None:
    assert clave_asignacion_box("PAC-101", "EV-0010") == "box:PAC-101:EV-0010"


def test_should_format_exact_escalation_reason_template() -> None:
    assert (
        formatear_motivo_escalamiento(origen=4, destino=3, espera_min=245, objetivo_min=120)
        == "escalada de C4 a C3: espera 245 min > 2 x 120 min"
    )


def test_should_order_ca1_and_ca2_queue_at_11_05_deterministically() -> None:
    # Arrange: CA1 & CA2 from 05_urgencia/ejemplos_aceptacion.json
    referencia = datetime(2026, 12, 16, 11, 5)
    objetivos = TiemposObjetivo()
    episodios = [
        _en_cola("PAC-101", 3, datetime(2026, 12, 16, 10, 0)),
        _en_cola("PAC-102", 4, datetime(2026, 12, 16, 10, 5)),
        _en_cola("PAC-103", 2, datetime(2026, 12, 16, 10, 20)),
        _en_cola("PAC-104", 4, datetime(2026, 12, 16, 7, 0)),
        # Non-EN_COLA episode must be excluded
        EpisodioPaciente(
            paciente_id="PAC-999",
            episodio=1,
            estado=EstadoEpisodio.EN_ATENCION,
            categoria=1,
            llegada_en=datetime(2026, 12, 16, 6, 0),
            triage_en=datetime(2026, 12, 16, 6, 0),
            ultimo_evento_en=datetime(2026, 12, 16, 6, 10),
        ),
    ]

    # Act
    cola = ordenar_cola(episodios, referencia, objetivos)

    # Assert
    assert [e.paciente_id for e in cola] == ["PAC-103", "PAC-104", "PAC-101", "PAC-102"]
    assert [e.posicion for e in cola] == [1, 2, 3, 4]
    assert cola[1].categoria_efectiva == 3
    assert cola[1].escalada is True
    assert cola[1].motivo == "escalada de C4 a C3: espera 245 min > 2 x 120 min"
    assert cola[0].escalada is False
    assert cola[0].motivo is None


def test_should_break_ties_by_paciente_id_when_category_and_wait_match() -> None:
    # Arrange
    referencia = datetime(2026, 12, 16, 10, 30)
    triage_en = datetime(2026, 12, 16, 10, 0)
    episodios = [
        _en_cola("PAC-200", 3, triage_en),
        _en_cola("PAC-100", 3, triage_en),
    ]

    # Act
    cola = ordenar_cola(episodios, referencia, TiemposObjetivo())

    # Assert
    assert [e.paciente_id for e in cola] == ["PAC-100", "PAC-200"]


def test_should_respect_exact_sla_and_escalation_boundaries() -> None:
    # Arrange: C4 target = 120 min, 2x = 240 min
    triage_en = datetime(2026, 12, 16, 7, 0)
    ep = _en_cola("PAC-104", 4, triage_en)
    objetivos = TiemposObjetivo()

    # Act & Assert: exactly 120 min -> no SLA breach
    res_120 = evaluar_estado_temporal([ep], datetime(2026, 12, 16, 9, 0), objetivos)
    assert res_120.alertas_tiempo_excedido == ()
    assert res_120.episodios_escalados == ()

    # Act & Assert: 121 min -> SLA breach, no escalation
    res_121 = evaluar_estado_temporal([ep], datetime(2026, 12, 16, 9, 1), objetivos)
    assert len(res_121.alertas_tiempo_excedido) == 1
    assert res_121.alertas_tiempo_excedido[0].desde_en == datetime(2026, 12, 16, 9, 0)
    assert res_121.episodios_escalados == ()

    # Act & Assert: exactly 240 min -> still no escalation
    res_240 = evaluar_estado_temporal([ep], datetime(2026, 12, 16, 11, 0), objetivos)
    assert res_240.episodios_escalados == ()

    # Act & Assert: 241 min -> single-step escalation
    res_241 = evaluar_estado_temporal([ep], datetime(2026, 12, 16, 11, 1), objetivos)
    assert len(res_241.episodios_escalados) == 1
    assert res_241.episodios_escalados[0].escalada_a == 3
    assert len(res_241.cambios_escalamiento) == 1
    assert res_241.cambios_escalamiento[0].ocurrido_en == datetime(2026, 12, 16, 11, 0)
    assert ep.escalada_a is None  # input remains unmutated


def test_should_never_escalate_c1_or_c2_even_after_double_target() -> None:
    # Arrange
    triage_en = datetime(2026, 12, 16, 8, 0)
    c1 = _en_cola("PAC-C1", 1, triage_en)
    c2 = _en_cola("PAC-C2", 2, triage_en)

    # Act
    res = evaluar_estado_temporal([c1, c2], datetime(2026, 12, 16, 9, 0), TiemposObjetivo())

    # Assert
    assert res.episodios_escalados == ()
    assert res.cambios_escalamiento == ()
    assert len(res.alertas_tiempo_excedido) == 2


def test_should_not_emit_duplicate_sla_alert_or_second_escalation() -> None:
    # Arrange
    triage_en = datetime(2026, 12, 16, 7, 0)
    ep = _en_cola("PAC-104", 4, triage_en, escalada_a=3)

    # Act
    res = evaluar_estado_temporal(
        [ep],
        datetime(2026, 12, 16, 11, 5),
        TiemposObjetivo(),
        episodios_con_alerta_excedido={("PAC-104", 1)},
    )

    # Assert
    assert res.alertas_tiempo_excedido == ()
    assert res.episodios_escalados == ()


def test_should_count_effective_c3_and_enforce_60_min_saturation_cooldown() -> None:
    # Arrange: 4 base C3 + 1 C4 escalated to C3 = 5 effective C3; 1 C3 escalated to C2 is excluded
    ref = datetime(2026, 12, 16, 7, 14)
    objetivos = TiemposObjetivo()
    episodios = [
        _en_cola("PAC-1", 3, datetime(2026, 12, 16, 7, 0)),
        _en_cola("PAC-2", 3, datetime(2026, 12, 16, 7, 2)),
        _en_cola("PAC-3", 3, datetime(2026, 12, 16, 7, 4)),
        _en_cola("PAC-4", 3, datetime(2026, 12, 16, 7, 6)),
        _en_cola("PAC-5", 4, datetime(2026, 12, 16, 3, 0)),  # 254 min > 240 -> C3
        _en_cola("PAC-6", 3, datetime(2026, 12, 16, 5, 0)),  # 134 min > 120 -> C2
    ]

    assert contar_c3_efectivos(episodios, ref, objetivos) == 5

    # Act & Assert: below threshold (4 effective C3) -> no saturation alert
    r_below = evaluar_estado_temporal(episodios[:4], ref, objetivos, ultima_saturacion_en=None)
    assert contar_c3_efectivos(episodios[:4], ref, objetivos) == 4
    assert r_below.alerta_saturacion is None

    # Act & Assert: first saturation alert emitted
    r1 = evaluar_estado_temporal(episodios, ref, objetivos, ultima_saturacion_en=None)
    assert r1.alerta_saturacion is not None
    assert r1.alerta_saturacion.tipo == "saturacion"
    assert r1.alerta_saturacion.emitida_en == ref
    assert r1.alerta_saturacion.datos["cantidad_c3"] == 5

    # Act & Assert: 59 min later -> suppressed
    r2 = evaluar_estado_temporal(
        episodios,
        datetime(2026, 12, 16, 8, 13),
        objetivos,
        ultima_saturacion_en=ref,
    )
    assert r2.alerta_saturacion is None

    # Act & Assert: 60 min later -> emitted again
    r3 = evaluar_estado_temporal(
        episodios,
        datetime(2026, 12, 16, 8, 14),
        objetivos,
        ultima_saturacion_en=ref,
    )
    assert r3.alerta_saturacion is not None


def test_should_keep_domain_layer_free_of_framework_io_and_wall_clock() -> None:
    dominio_dir = Path(__file__).resolve().parents[2] / "src" / "urgencia" / "dominio"
    forbidden = ("fastapi", "sqlite3", "httpx", "datetime.now")
    for py_file in dominio_dir.glob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in content, f"Forbidden token {token!r} found in {py_file.name}"


def test_should_raise_value_error_on_unsupported_category_or_aware_datetime() -> None:
    objetivos = TiemposObjetivo()
    aware = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)
    naive = datetime(2026, 12, 16, 10, 0)

    with pytest.raises(ValueError, match="Unsupported triage category"):
        objetivos.para_categoria(99)

    with pytest.raises(ValueError, match="naive local"):
        calcular_espera_min(aware, naive)

    with pytest.raises(ValueError, match="naive local"):
        evaluar_estado_temporal([], aware, objetivos)


def test_should_escalate_c5_to_c4_once_and_never_re_escalate_to_c3() -> None:
    # Arrange: C5 target = 240 min, 2x = 480 min
    triage_en = datetime(2026, 12, 16, 0, 0)
    objetivos = TiemposObjetivo()
    ep_c5 = _en_cola("PAC-C5", 5, triage_en)

    # Act & Assert: 480 min -> no escalation
    res_480 = evaluar_estado_temporal([ep_c5], datetime(2026, 12, 16, 8, 0), objetivos)
    assert res_480.episodios_escalados == ()

    # Act & Assert: 481 min -> escalates C5 -> C4
    res_481 = evaluar_estado_temporal([ep_c5], datetime(2026, 12, 16, 8, 1), objetivos)
    assert len(res_481.episodios_escalados) == 1
    escalated = res_481.episodios_escalados[0]
    assert escalated.categoria == 5
    assert escalated.escalada_a == 4

    # Act & Assert: 721 min later -> remains C4, never re-escalates to C3
    res_721 = evaluar_estado_temporal(
        [escalated],
        datetime(2026, 12, 16, 12, 1),
        objetivos,
        episodios_con_alerta_excedido={("PAC-C5", 1)},
    )
    assert res_721.episodios_escalados == ()
    assert res_721.cambios_escalamiento == ()
    cola = ordenar_cola([escalated], datetime(2026, 12, 16, 12, 1), objetivos)
    assert cola[0].categoria_base == 5
    assert cola[0].categoria_efectiva == 4
    assert cola[0].escalada is True
    assert cola[0].motivo == "escalada de C5 a C4: espera 721 min > 2 x 240 min"


def test_should_exclude_c3_escalated_to_c2_and_non_waiting_episodes_from_saturation() -> None:
    """Only EN_COLA episodes with effective C3 count toward saturation."""
    objetivos = TiemposObjetivo()  # C3: 60 min (2x=120), C4: 120 min (2x=240)
    ref = datetime(2026, 12, 16, 10, 0)

    c3_en_cola = [_en_cola(f"PAC-C3-{i}", 3, datetime(2026, 12, 16, 9, 30)) for i in range(1, 5)]
    c3_escalated_to_c2 = replace(
        _en_cola("PAC-ESC-C2", 3, datetime(2026, 12, 16, 7, 50)),
        escalada_a=2,
    )
    c3_en_atencion = replace(
        _en_cola("PAC-ATENCION", 3, datetime(2026, 12, 16, 9, 10)),
        estado=EstadoEpisodio.EN_ATENCION,
    )
    c3_cerrado = replace(
        _en_cola("PAC-CERRADO", 3, datetime(2026, 12, 16, 9, 0)),
        estado=EstadoEpisodio.CERRADO,
    )

    episodios = [*c3_en_cola, c3_escalated_to_c2, c3_en_atencion, c3_cerrado]
    assert contar_c3_efectivos(episodios, ref, objetivos) == 4
    res_below = evaluar_estado_temporal(episodios, ref, objetivos)
    assert res_below.alerta_saturacion is None

    # Adding 1 C4 episode that escalates to C3 at ref pushes effective C3 count 4 -> 5
    c4_to_c3 = _en_cola("PAC-C4-ESC", 4, datetime(2026, 12, 16, 5, 59))  # 241 min > 240
    res_at_threshold = evaluar_estado_temporal([*episodios, c4_to_c3], ref, objetivos)
    assert res_at_threshold.alerta_saturacion is not None
    assert res_at_threshold.alerta_saturacion.datos == {"cantidad_c3": 5, "umbral": 5}


def test_should_respect_custom_saturation_threshold_and_cooldown_window() -> None:
    """Custom threshold and cooldown window parameters control saturation emission."""
    objetivos = TiemposObjetivo()
    t0 = datetime(2026, 12, 16, 10, 0)
    episodios = [_en_cola(f"PAC-{i}", 3, t0) for i in range(1, 4)]  # 3 C3

    res_emit = evaluar_estado_temporal(
        episodios,
        t0,
        objetivos,
        umbral_saturacion_c3=3,
        ventana_saturacion_min=30,
    )
    assert res_emit.alerta_saturacion is not None
    assert res_emit.alerta_saturacion.datos == {"cantidad_c3": 3, "umbral": 3}

    res_suppressed = evaluar_estado_temporal(
        episodios,
        t0 + timedelta(minutes=29),
        objetivos,
        ultima_saturacion_en=t0,
        umbral_saturacion_c3=3,
        ventana_saturacion_min=30,
    )
    assert res_suppressed.alerta_saturacion is None

    res_reemitted = evaluar_estado_temporal(
        episodios,
        t0 + timedelta(minutes=30),
        objetivos,
        ultima_saturacion_en=t0,
        umbral_saturacion_c3=3,
        ventana_saturacion_min=30,
    )
    assert res_reemitted.alerta_saturacion is not None


def test_should_reject_non_positive_saturation_threshold_or_window() -> None:
    """Domain boundary rejects umbral_saturacion_c3 < 1 or ventana_saturacion_min < 1."""
    objetivos = TiemposObjetivo()
    t0 = datetime(2026, 12, 16, 10, 0)

    with pytest.raises(ValueError, match="umbral_saturacion_c3"):
        evaluar_estado_temporal([], t0, objetivos, umbral_saturacion_c3=0)

    with pytest.raises(ValueError, match="ventana_saturacion_min"):
        evaluar_estado_temporal([], t0, objetivos, ventana_saturacion_min=0)
