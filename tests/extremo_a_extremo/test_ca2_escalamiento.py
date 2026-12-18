"""End-to-end acceptance test for CA2 (SLA breach and escalation, HU-03)."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.aplicacion.consultar_cola import tiempos_objetivo_desde_config
from urgencia.aplicacion.evaluacion_temporal import ejecutar_evaluacion_temporal
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

DATASET_EVENTOS = Path("05_urgencia/eventos.jsonl")
EJEMPLOS_ACEPTACION = Path("05_urgencia/ejemplos_aceptacion.json")


def test_should_satisfy_ca2_sla_breach_escalation_and_alerts_e2e(tmp_path: Path) -> None:
    """Ingest PAC-101..104 from 05_urgencia/eventos.jsonl and verify CA2."""
    ejemplos = json.loads(EJEMPLOS_ACEPTACION.read_text(encoding="utf-8"))
    ca12 = ejemplos["criterios_1_y_2"]
    corte = ca12["corte"]  # "2026-12-16T11:05"
    esperada = ca12["cola_esperada"]
    pacientes_objetivo = {"PAC-101", "PAC-102", "PAC-103", "PAC-104"}

    db_path = tmp_path / "ca2_e2e.db"
    config = UrgenciaConfig(
        URGENCIA_BD=db_path,
        RUTA_TIEMPOS_OBJETIVO=Path("05_urgencia/tiempos_objetivo.json"),
    )
    reloj = RelojFijo(datetime.fromisoformat(corte))
    app = create_app(config=config, reloj=reloj)
    client = TestClient(app)

    for linea in DATASET_EVENTOS.read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        ev = json.loads(linea)
        if ev.get("paciente_id") in pacientes_objetivo and ev.get("fecha_hora", "") <= corte:
            resp = client.post("/eventos", json=ev)
            assert resp.status_code in (200, 201), f"Unexpected status for {ev}: {resp.text}"

    repo = RepositorioSQLite(db_path)
    objetivos = tiempos_objetivo_desde_config(config.tiempos_objetivo)
    res_eval = ejecutar_evaluacion_temporal(repo, reloj, objetivos)
    assert res_eval.escalamientos == 1
    assert res_eval.alertas_excedido >= 1

    # Verify queue matches CA1 & CA2 expected output
    resp_cola = client.get("/cola", params={"referencia": corte})
    assert resp_cola.status_code == 200
    cola = resp_cola.json()["cola"]
    assert len(cola) == len(esperada)
    for actual, exp in zip(cola, esperada, strict=True):
        assert actual["paciente_id"] == exp["paciente_id"]
        assert actual["categoria_efectiva"] == exp["categoria_efectiva"]
        assert actual["escalada"] == exp["escalada"]
        assert actual["motivo"] == exp["motivo"]

    # Verify PAC-104 tiempo_excedido alert via GET /alertas
    resp_alertas = client.get(
        "/alertas", params={"tipo": "tiempo_excedido", "paciente_id": "PAC-104"}
    )
    assert resp_alertas.status_code == 200
    alertas_body = resp_alertas.json()
    assert alertas_body["total"] == 1
    alerta = alertas_body["alertas"][0]
    assert alerta["emitida_en"] == "2026-12-16T11:05"
    assert alerta["desde_en"] == "2026-12-16T09:00"
    assert alerta["datos"]["espera_min"] == 245

    # Verify idempotency on subsequent cycle
    reloj.avanzar(timedelta(minutes=5))
    res_eval_2 = ejecutar_evaluacion_temporal(RepositorioSQLite(db_path), reloj, objetivos)
    assert res_eval_2.escalamientos == 0
    assert (
        client.get("/alertas", params={"tipo": "tiempo_excedido", "paciente_id": "PAC-104"}).json()[
            "total"
        ]
        == 1
    )
