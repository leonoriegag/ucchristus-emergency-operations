"""Integration tests for GET /alertas read-only API endpoint (HU-03)."""

from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.aplicacion.consultar_cola import tiempos_objetivo_desde_config
from urgencia.aplicacion.evaluacion_temporal import ejecutar_evaluacion_temporal
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import abrir_conexion
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite


def _crear_cliente(tmp_path: Path, ahora: datetime) -> tuple[TestClient, Path, RelojFijo]:
    db_path = tmp_path / "alertas_api.db"
    config = UrgenciaConfig(
        URGENCIA_BD=db_path,
        RUTA_TIEMPOS_OBJETIVO=Path("05_urgencia/tiempos_objetivo.json"),
    )
    reloj = RelojFijo(ahora)
    app = create_app(config=config, reloj=reloj)
    return TestClient(app), db_path, reloj


def test_should_return_empty_alerts_list_when_none_exist(tmp_path: Path) -> None:
    client, _, _ = _crear_cliente(tmp_path, datetime(2026, 12, 16, 10, 0))
    resp = client.get("/alertas")
    assert resp.status_code == 200
    assert resp.json() == {"total": 0, "alertas": []}


def test_should_list_and_filter_persisted_alerts_read_only(tmp_path: Path) -> None:
    client, db_path, reloj = _crear_cliente(tmp_path, datetime(2026, 12, 16, 11, 5))

    eventos = [
        {
            "event_id": "EV-1",
            "paciente_id": "PAC-104",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T06:55",
        },
        {
            "event_id": "EV-2",
            "paciente_id": "PAC-104",
            "tipo": "triage",
            "fecha_hora": "2026-12-16T07:00",
            "categoria": 4,
        },
        {
            "event_id": "EV-3",
            "paciente_id": "PAC-101",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T09:55",
        },
        {
            "event_id": "EV-4",
            "paciente_id": "PAC-101",
            "tipo": "triage",
            "fecha_hora": "2026-12-16T10:00",
            "categoria": 3,
        },
    ]
    for ev in eventos:
        r = client.post("/eventos", json=ev)
        assert r.status_code == 201

    repo = RepositorioSQLite(db_path)
    objetivos = tiempos_objetivo_desde_config(client.app.state.config.tiempos_objetivo)
    ejecutar_evaluacion_temporal(repo, reloj, objetivos)

    # List all
    r_all = client.get("/alertas")
    assert r_all.status_code == 200
    body = r_all.json()
    assert body["total"] == 2
    assert len(body["alertas"]) == 2
    assert {a["paciente_id"] for a in body["alertas"]} == {"PAC-104", "PAC-101"}

    # Filter by tipo and paciente_id
    r_pac = client.get("/alertas", params={"tipo": "tiempo_excedido", "paciente_id": "PAC-104"})
    assert r_pac.status_code == 200
    pac_body = r_pac.json()
    assert pac_body["total"] == 1
    item = pac_body["alertas"][0]
    assert item["tipo"] == "tiempo_excedido"
    assert item["emitida_en"] == "2026-12-16T11:05"
    assert item["desde_en"] == "2026-12-16T09:00"
    assert item["paciente_id"] == "PAC-104"
    assert item["episodio"] == 1
    assert item["datos"]["categoria"] == 4
    assert item["datos"]["objetivo_min"] == 120
    assert item["datos"]["espera_min"] == 245

    # Filter by limit
    r_lim = client.get("/alertas", params={"limit": 1})
    assert r_lim.status_code == 200
    assert r_lim.json()["total"] == 2
    assert len(r_lim.json()["alertas"]) == 1

    # Filter by time range
    r_range = client.get(
        "/alertas",
        params={"desde": "2026-12-16T11:00", "hasta": "2026-12-16T11:05"},
    )
    assert r_range.status_code == 200
    assert r_range.json()["total"] == 2

    # Verify read-only: no extra rows written
    with abrir_conexion(db_path) as conn:
        alerta_count = conn.execute("SELECT COUNT(*) FROM alerta").fetchone()[0]
        cambio_count = conn.execute("SELECT COUNT(*) FROM cambio_estado").fetchone()[0]
        assert alerta_count == 2
        assert cambio_count == 5  # 4 event transitions + 1 escalation


def test_should_return_422_for_invalid_alert_query_filters(tmp_path: Path) -> None:
    client, _, _ = _crear_cliente(tmp_path, datetime(2026, 12, 16, 11, 5))

    r_limit = client.get("/alertas", params={"limit": 0})
    assert r_limit.status_code == 422
    assert r_limit.json()["error"]["codigo"] == "filtro_invalido"

    r_limit_max = client.get("/alertas", params={"limit": 501})
    assert r_limit_max.status_code == 422
    assert r_limit_max.json()["error"]["codigo"] == "filtro_invalido"

    r_desde = client.get("/alertas", params={"desde": "invalid-date"})
    assert r_desde.status_code == 422
    assert r_desde.json()["error"]["codigo"] == "filtro_invalido"

    r_tipo = client.get("/alertas", params={"tipo": "inexistente"})
    assert r_tipo.status_code == 422
    assert r_tipo.json()["error"]["codigo"] == "filtro_invalido"


def test_should_list_saturation_alerts_via_get_alertas_read_only(tmp_path: Path) -> None:
    """GET /alertas?tipo=saturacion returns persisted saturation alerts without DB writes."""
    client, db_path, reloj = _crear_cliente(tmp_path, datetime(2026, 12, 16, 7, 14))

    for idx in range(1, 6):
        pac = f"PAC-SAT-{idx}"
        r_llegada = client.post(
            "/eventos",
            json={
                "event_id": f"EV-LL-{idx}",
                "paciente_id": pac,
                "tipo": "llegada",
                "fecha_hora": f"2026-12-16T07:0{idx}",
            },
        )
        assert r_llegada.status_code == 201
        r_triage = client.post(
            "/eventos",
            json={
                "event_id": f"EV-TR-{idx}",
                "paciente_id": pac,
                "tipo": "triage",
                "fecha_hora": f"2026-12-16T07:0{idx + 3}",
                "categoria": 3,
            },
        )
        assert r_triage.status_code == 201

    repo = RepositorioSQLite(db_path)
    cfg = client.app.state.config
    objetivos = tiempos_objetivo_desde_config(cfg.tiempos_objetivo)
    res = ejecutar_evaluacion_temporal(
        repo,
        reloj,
        objetivos,
        umbral_saturacion_c3=cfg.SATURACION_UMBRAL_C3,
        ventana_saturacion_min=cfg.SATURACION_VENTANA_MIN,
    )
    assert res.saturacion_emitida is True

    r_sat = client.get("/alertas", params={"tipo": "saturacion"})
    assert r_sat.status_code == 200
    body = r_sat.json()
    assert body["total"] == 1
    assert len(body["alertas"]) == 1
    alerta = body["alertas"][0]
    assert alerta["tipo"] == "saturacion"
    assert alerta["emitida_en"] == "2026-12-16T07:14"
    assert alerta["desde_en"] == "2026-12-16T07:14"
    assert alerta["paciente_id"] is None
    assert alerta["episodio"] is None
    assert alerta["datos"] == {"cantidad_c3": 5, "umbral": 5}

    with abrir_conexion(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM alerta WHERE tipo = 'saturacion'").fetchone()[0]
        assert count == 1
