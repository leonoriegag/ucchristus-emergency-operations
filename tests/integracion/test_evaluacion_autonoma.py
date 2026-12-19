"""Integration tests for autonomous periodic temporal evaluation (HU-09)."""

import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.aplicacion.planificador_temporal import ejecutar_ciclo_temporal
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite


def _post_llegada_y_triage(
    client: TestClient,
    paciente_id: str,
    fecha_llegada: str,
    fecha_triage: str,
    categoria: int = 3,
    suffix: str = "",
) -> None:
    r1 = client.post(
        "/eventos",
        json={
            "event_id": f"EV-L-{paciente_id}{suffix}",
            "tipo": "llegada",
            "fecha_hora": fecha_llegada,
            "paciente_id": paciente_id,
        },
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/eventos",
        json={
            "event_id": f"EV-T-{paciente_id}{suffix}",
            "tipo": "triage",
            "fecha_hora": fecha_triage,
            "paciente_id": paciente_id,
            "categoria": categoria,
        },
    )
    assert r2.status_code == 201


def test_should_run_periodic_evaluation_in_lifespan_without_incoming_events(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lifespan background task evaluates overdue episodes when clock advances without events."""
    db_path = tmp_path / "autonoma.db"
    t0 = datetime(2026, 12, 18, 10, 0)
    reloj = RelojFijo(t0)
    config = UrgenciaConfig(
        URGENCIA_BD=db_path,
        EVALUACION_INTERVALO_SEG=0.02,
        EVALUACION_AUTONOMA_HABILITADA=True,
    )

    import urgencia.api.app as app_mod

    tick_event = threading.Event()
    original_ciclo = app_mod.ejecutar_ciclo_temporal

    def _spy_ciclo(cfg: UrgenciaConfig, rlj: RelojFijo):
        res = original_ciclo(cfg, rlj)
        if res is not None and res.escalamientos > 0:
            tick_event.set()
        return res

    monkeypatch.setattr(app_mod, "ejecutar_ciclo_temporal", _spy_ciclo)

    app = create_app(config=config, reloj=reloj)
    with TestClient(app) as client:
        _post_llegada_y_triage(
            client,
            "PAC-AUTO-1",
            "2026-12-18T09:55",
            "2026-12-18T10:00",
            categoria=3,
        )
        # Advance operational clock past 2 * 60 min without sending any new event
        reloj.avanzar(timedelta(minutes=121))
        assert tick_event.wait(timeout=2.0), "Background temporal evaluation did not run"

        alertas_resp = client.get("/alertas")
        assert alertas_resp.status_code == 200
        tipos = {a["tipo"] for a in alertas_resp.json()["alertas"]}
        assert "tiempo_excedido" in tipos

        cola_resp = client.get("/cola")
        assert cola_resp.status_code == 200
        item = cola_resp.json()["cola"][0]
        assert item["categoria_efectiva"] == 2
        assert item["escalada"] is True


def test_should_keep_get_endpoints_read_only_when_autonomous_evaluation_disabled(
    tmp_path: Path,
) -> None:
    """GET /cola and GET /alertas never persist alerts or escalations when disabled."""
    db_path = tmp_path / "readonly.db"
    t0 = datetime(2026, 12, 18, 10, 0)
    reloj = RelojFijo(t0)
    config = UrgenciaConfig(
        URGENCIA_BD=db_path,
        EVALUACION_AUTONOMA_HABILITADA=False,
    )
    app = create_app(config=config, reloj=reloj)

    with TestClient(app) as client:
        _post_llegada_y_triage(
            client,
            "PAC-RO-1",
            "2026-12-18T09:55",
            "2026-12-18T10:00",
            categoria=3,
        )
        reloj.avanzar(timedelta(minutes=121))

        cola_resp = client.get("/cola")
        assert cola_resp.status_code == 200
        assert cola_resp.json()["cola"][0]["escalada"] is True

        alertas_resp = client.get("/alertas")
        assert alertas_resp.status_code == 200
        assert alertas_resp.json()["total"] == 0

    repo = RepositorioSQLite(db_path)
    total, _ = repo.listar_alertas()
    assert total == 0


def test_should_reevaluate_overdue_episodes_on_restart_without_duplicates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Restarting app with lifespan enabled re-evaluates safely without duplicates."""
    db_path = tmp_path / "restart.db"
    t0 = datetime(2026, 12, 18, 10, 0)
    reloj = RelojFijo(t0)
    config_manual = UrgenciaConfig(
        URGENCIA_BD=db_path,
        EVALUACION_AUTONOMA_HABILITADA=False,
    )

    # First run: ingest 5 C3 episodes and evaluate at t0 + 61 min
    app1 = create_app(config=config_manual, reloj=reloj)
    with TestClient(app1) as client1:
        for idx in range(1, 6):
            _post_llegada_y_triage(
                client1,
                f"PAC-RST-{idx}",
                "2026-12-18T09:55",
                "2026-12-18T10:00",
                categoria=3,
            )

    reloj.avanzar(timedelta(minutes=61))
    res1 = ejecutar_ciclo_temporal(config_manual, reloj)
    assert res1 is not None
    assert res1.alertas_excedido == 5
    assert res1.saturacion_emitida is True

    # Simulate restart with autonomous lifespan enabled at t0 + 121 min
    reloj.avanzar(timedelta(minutes=60))
    config_restart = UrgenciaConfig(
        URGENCIA_BD=db_path,
        EVALUACION_INTERVALO_SEG=0.02,
        EVALUACION_AUTONOMA_HABILITADA=True,
    )

    import urgencia.api.app as app_mod

    tick_done = threading.Event()
    ticks_seen = 0
    original_ciclo = app_mod.ejecutar_ciclo_temporal

    def _spy_restart(cfg: UrgenciaConfig, rlj: RelojFijo):
        nonlocal ticks_seen
        res = original_ciclo(cfg, rlj)
        ticks_seen += 1
        if ticks_seen >= 2:
            tick_done.set()
        return res

    monkeypatch.setattr(app_mod, "ejecutar_ciclo_temporal", _spy_restart)

    app2 = create_app(config=config_restart, reloj=reloj)
    with TestClient(app2) as client2:
        assert tick_done.wait(timeout=2.0), "Restarted lifespan scheduler did not execute ticks"
        cola_resp = client2.get("/cola")
        assert cola_resp.status_code == 200
        assert all(item["escalada"] is True for item in cola_resp.json()["cola"])

    repo = RepositorioSQLite(db_path)
    total_exc, _ = repo.listar_alertas(tipo="tiempo_excedido")
    total_sat, _ = repo.listar_alertas(tipo="saturacion")
    assert total_exc == 5
    assert total_sat == 1
