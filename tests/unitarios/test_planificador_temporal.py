"""Unit tests for the autonomous temporal evaluation runner and config (HU-09)."""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.dobles import RelojFijo
from urgencia.aplicacion.planificador_temporal import ejecutar_ciclo_temporal
from urgencia.config import UrgenciaConfig
from urgencia.dominio.modelos import EpisodioPaciente, EstadoEpisodio
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite


def test_should_expose_autonomous_evaluation_defaults_in_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """UrgenciaConfig provides valid defaults and rejects non-positive intervals."""
    monkeypatch.delenv("EVALUACION_AUTONOMA_HABILITADA", raising=False)
    config = UrgenciaConfig(URGENCIA_BD=tmp_path / "test.db")
    assert config.EVALUACION_INTERVALO_SEG == 10.0
    assert config.EVALUACION_AUTONOMA_HABILITADA is True

    with pytest.raises(ValidationError):
        UrgenciaConfig(URGENCIA_BD=tmp_path / "test.db", EVALUACION_INTERVALO_SEG=0)

    with pytest.raises(ValidationError):
        UrgenciaConfig(URGENCIA_BD=tmp_path / "test.db", EVALUACION_INTERVALO_SEG=-1.5)


def test_should_execute_single_temporal_cycle_and_persist_sla_breach(tmp_path: Path) -> None:
    """ejecutar_ciclo_temporal persists SLA breaches using config and injected clock."""
    db_path = tmp_path / "ciclo.db"
    aplicar_migraciones(db_path)
    config = UrgenciaConfig(URGENCIA_BD=db_path)

    t0 = datetime(2026, 12, 18, 10, 0)
    repo = RepositorioSQLite(db_path)
    repo.ejecutar_en_transaccion(
        lambda tx: tx.guardar_episodio(
            EpisodioPaciente(
                paciente_id="PAC-1",
                episodio=1,
                estado=EstadoEpisodio.EN_COLA,
                llegada_en=t0 - timedelta(minutes=5),
                triage_en=t0,
                ultimo_evento_en=t0,
                categoria=3,
            )
        )
    )

    reloj = RelojFijo(t0 + timedelta(minutes=61))
    resultado = ejecutar_ciclo_temporal(config, reloj)

    assert resultado is not None
    assert resultado.alertas_excedido == 1
    assert resultado.escalamientos == 0
    total, alertas = repo.listar_alertas(tipo="tiempo_excedido")
    assert total == 1
    assert len(alertas) == 1


def test_should_isolate_recoverable_errors_and_continue_next_tick(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failure on tick 1 is logged as structured JSON and tick 2 still succeeds."""
    db_path = tmp_path / "resiliente.db"
    aplicar_migraciones(db_path)
    config = UrgenciaConfig(URGENCIA_BD=db_path)

    t0 = datetime(2026, 12, 18, 10, 0)
    repo = RepositorioSQLite(db_path)
    repo.ejecutar_en_transaccion(
        lambda tx: tx.guardar_episodio(
            EpisodioPaciente(
                paciente_id="PAC-2",
                episodio=1,
                estado=EstadoEpisodio.EN_COLA,
                llegada_en=t0 - timedelta(minutes=5),
                triage_en=t0,
                ultimo_evento_en=t0,
                categoria=3,
            )
        )
    )

    reloj = RelojFijo(t0 + timedelta(minutes=61))
    llamadas = 0
    import urgencia.aplicacion.planificador_temporal as planificador_mod

    original_eval = planificador_mod.ejecutar_evaluacion_temporal

    def _falla_primero(*args, **kwargs):
        nonlocal llamadas
        llamadas += 1
        if llamadas == 1:
            raise RuntimeError("transient sqlite lock")
        return original_eval(*args, **kwargs)

    monkeypatch.setattr(planificador_mod, "ejecutar_evaluacion_temporal", _falla_primero)

    with caplog.at_level(logging.ERROR, logger="urgencia.aplicacion.planificador_temporal"):
        res1 = ejecutar_ciclo_temporal(config, reloj)
        res2 = ejecutar_ciclo_temporal(config, reloj)

    assert res1 is None
    assert res2 is not None
    assert res2.alertas_excedido == 1
    assert len(caplog.records) == 1
    payload = json.loads(caplog.records[0].message)
    assert payload["componente"] == "aplicacion"
    assert payload["operacion"] == "planificador_temporal"
    assert payload["resultado"] == "error"
    assert "transient sqlite lock" in payload["error"]
