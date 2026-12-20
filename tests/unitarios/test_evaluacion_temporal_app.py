"""Unit tests for the temporal evaluation application use case (RT-06)."""

from datetime import datetime, timedelta

from tests.dobles import RelojFijo, RepositorioEnMemoria
from urgencia.aplicacion.evaluacion_temporal import (
    ResultadoEvaluacionOperativa,
    ejecutar_evaluacion_temporal,
)
from urgencia.dominio.modelos import EpisodioPaciente, EstadoEpisodio, TiemposObjetivo

TIEMPOS = TiemposObjetivo({1: 0, 2: 15, 3: 30, 4: 60, 5: 120})


def _episodio_en_cola(paciente_id: str, categoria: int, triage_en: datetime) -> EpisodioPaciente:
    return EpisodioPaciente(
        paciente_id=paciente_id,
        episodio=1,
        estado=EstadoEpisodio.EN_COLA,
        llegada_en=triage_en - timedelta(minutes=5),
        triage_en=triage_en,
        ultimo_evento_en=triage_en,
        categoria=categoria,
    )


def test_should_trigger_sla_escalation_and_saturation_when_clock_advances_without_events() -> None:
    """Advancing RelojFijo without new events persists SLA breach, escalation, and saturation."""
    t0 = datetime(2026, 12, 17, 10, 0)
    reloj = RelojFijo(t0)
    repo = RepositorioEnMemoria()
    repo.actualizar_reloj_dominio(t0)

    for idx in range(1, 6):
        repo.guardar_episodio(_episodio_en_cola(f"PAC-{idx}", categoria=3, triage_en=t0))

    # At t0 + 31 min: 5 C3 episodes exceed 30 min -> 5 tiempo_excedido + 1 saturacion
    reloj.avanzar(timedelta(minutes=31))
    res1 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert isinstance(res1, ResultadoEvaluacionOperativa)
    assert res1.referencia == datetime(2026, 12, 17, 10, 31)
    assert res1.alertas_excedido == 5
    assert res1.escalamientos == 0
    assert res1.saturacion_emitida is True
    assert repo.obtener_reloj_dominio() == t0

    # Re-run at t0 + 45 min: idempotent (no new alerts, no escalations yet)
    reloj.avanzar(timedelta(minutes=14))
    res2 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res2.alertas_excedido == 0
    assert res2.escalamientos == 0
    assert res2.saturacion_emitida is False

    # Advance to t0 + 61 min (> 2 * 30 min): all 5 C3 escalate to C2, no new saturation yet
    reloj.avanzar(timedelta(minutes=16))
    res3 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res3.alertas_excedido == 0
    assert res3.escalamientos == 5
    assert res3.saturacion_emitida is False
    assert all(ep.escalada_a == 2 for ep in repo.listar_episodios_en_cola())
    assert repo.obtener_reloj_dominio() == t0
    assert len(repo._cambios) == 5
    assert all(
        c.tipo == "escalamiento"
        and c.desde == "C3"
        and c.hasta == "C2"
        and c.causa_tipo == "tiempo"
        and c.causa_id
        for c in repo._cambios
    )

    # Re-run at t0 + 65 min: escalations are not duplicated
    reloj.avanzar(timedelta(minutes=4))
    res4 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res4.escalamientos == 0
    assert res4.alertas_excedido == 0
    assert res4.saturacion_emitida is False


def test_should_emit_new_saturation_after_cooldown_expires_on_test_clock() -> None:
    """Fast-forwarding RelojFijo past 60 min cooldown allows a new saturacion alert."""
    t0 = datetime(2026, 12, 17, 10, 0)
    reloj = RelojFijo(t0)
    repo = RepositorioEnMemoria()

    # 5 C4 episodes that escalate to C3 at t0 + 121 min
    for idx in range(1, 6):
        repo.guardar_episodio(_episodio_en_cola(f"PAC-C4-{idx}", categoria=4, triage_en=t0))

    reloj.avanzar(timedelta(minutes=121))
    res1 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res1.escalamientos == 5
    assert res1.saturacion_emitida is True

    reloj.avanzar(timedelta(minutes=60))
    res2 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res2.saturacion_emitida is True


def test_should_reject_timezone_aware_referencia_in_evaluacion_temporal() -> None:
    """Verify ejecutar_evaluacion_temporal rejects timezone-aware referencia instead of coercing."""
    from datetime import UTC

    import pytest

    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0))
    repo = RepositorioEnMemoria()

    with pytest.raises(ValueError, match="naive"):
        ejecutar_evaluacion_temporal(
            repo,
            reloj,
            TIEMPOS,
            referencia=datetime(2026, 12, 17, 10, 30, tzinfo=UTC),
        )


def test_should_suppress_saturation_at_59_min_and_reemit_at_60_min_without_events() -> None:
    """Operational clock advance suppresses at 59 min and re-emits at 60 min."""
    t0 = datetime(2026, 12, 17, 10, 0)
    reloj = RelojFijo(t0)
    repo = RepositorioEnMemoria()

    for idx in range(1, 6):
        repo.guardar_episodio(_episodio_en_cola(f"PAC-SAT-{idx}", categoria=3, triage_en=t0))

    res1 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res1.saturacion_emitida is True

    reloj.avanzar(timedelta(minutes=59))
    res_59 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res_59.saturacion_emitida is False

    reloj.avanzar(timedelta(minutes=1))
    res_60 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res_60.saturacion_emitida is True


def test_should_propagate_urgencia_config_saturation_settings(tmp_path) -> None:
    """UrgenciaConfig SATURACION_UMBRAL_C3 and SATURACION_VENTANA_MIN drive evaluation."""
    from urgencia.config import UrgenciaConfig

    config = UrgenciaConfig(
        URGENCIA_BD=tmp_path / "cfg.db",
        SATURACION_UMBRAL_C3=3,
        SATURACION_VENTANA_MIN=30,
    )
    t0 = datetime(2026, 12, 17, 10, 0)
    reloj = RelojFijo(t0)
    repo = RepositorioEnMemoria()

    for idx in range(1, 4):
        repo.guardar_episodio(_episodio_en_cola(f"PAC-CFG-{idx}", categoria=3, triage_en=t0))

    res1 = ejecutar_evaluacion_temporal(
        repo,
        reloj,
        TIEMPOS,
        umbral_saturacion_c3=config.SATURACION_UMBRAL_C3,
        ventana_saturacion_min=config.SATURACION_VENTANA_MIN,
    )
    assert res1.saturacion_emitida is True

    reloj.avanzar(timedelta(minutes=30))
    res2 = ejecutar_evaluacion_temporal(
        repo,
        reloj,
        TIEMPOS,
        umbral_saturacion_c3=config.SATURACION_UMBRAL_C3,
        ventana_saturacion_min=config.SATURACION_VENTANA_MIN,
    )
    assert res2.saturacion_emitida is True
