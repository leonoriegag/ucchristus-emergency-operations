"""Integration tests for POST /eventos and POST /eventos/lote reception auditing."""

from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import abrir_conexion


def _make_client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "urgencia_api.db"
    config = UrgenciaConfig(URGENCIA_BD=db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0, 0))
    app = create_app(config=config, reloj=reloj)
    return TestClient(app), db_path


def test_should_return_200_and_audit_accepted_and_duplicate_events(tmp_path: Path) -> None:
    """Verify POST /eventos returns 200 for accepted and duplicate events with audit rows."""
    client, db_path = _make_client(tmp_path)
    payload = {
        "event_id": "EV-API-1",
        "paciente_id": "PAC-API-1",
        "tipo": "llegada",
        "fecha_hora": "2026-12-17T10:00",
    }

    resp1 = client.post("/eventos", json=payload)
    resp2 = client.post("/eventos", json=payload)

    assert resp1.status_code == 200
    assert resp1.json()["resultado"] == "aceptado"
    assert resp1.json()["episodio"] == 1
    assert resp1.json()["estado"] == "REGISTRADO"

    assert resp2.status_code == 200
    assert resp2.json() == {
        "resultado": "duplicado",
        "event_id": "EV-API-1",
        "paciente_id": "PAC-API-1",
    }

    with abrir_conexion(db_path) as conn:
        rows = conn.execute(
            "SELECT resultado, motivo_codigo FROM evento_recibido "
            "WHERE event_id = 'EV-API-1' ORDER BY id;"
        ).fetchall()
    assert [tuple(r) for r in rows] == [("aceptado", None), ("duplicado", None)]


def test_should_return_400_and_persist_audit_for_malformed_json_and_missing_ids(
    tmp_path: Path,
) -> None:
    """Verify malformed JSON and missing identifiers return 400 and persist to evento_recibido."""
    client, db_path = _make_client(tmp_path)

    resp_bad = client.post(
        "/eventos",
        content=b"{malformed-json",
        headers={"Content-Type": "application/json"},
    )
    resp_missing = client.post(
        "/eventos",
        json={"paciente_id": "PAC-NO-ID", "tipo": "llegada"},
    )

    assert resp_bad.status_code == 400
    assert resp_bad.json()["error"]["codigo"] == "payload_invalido"

    assert resp_missing.status_code == 400
    assert resp_missing.json()["error"]["codigo"] == "payload_invalido"

    with abrir_conexion(db_path) as conn:
        rows = conn.execute(
            "SELECT event_id, resultado, motivo_codigo FROM evento_recibido ORDER BY id;"
        ).fetchall()
    assert len(rows) == 2
    assert str(rows[0]["event_id"]).startswith("INVALID:")
    assert rows[0]["resultado"] == "rechazado"
    assert rows[0]["motivo_codigo"] == "payload_invalido"
    assert str(rows[1]["event_id"]).startswith("INVALID:")
    assert rows[1]["motivo_codigo"] == "payload_invalido"


def test_should_return_422_and_audit_domain_rejection_and_inconsistent_duplicate(
    tmp_path: Path,
) -> None:
    """Verify 422 responses for domain rejections and duplicado_inconsistente."""
    client, db_path = _make_client(tmp_path)

    resp_unknown = client.post(
        "/eventos",
        json={
            "event_id": "EV-UNK",
            "paciente_id": "PAC-UNK",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T10:00",
            "categoria": 2,
        },
    )
    assert resp_unknown.status_code == 422
    assert resp_unknown.json()["motivo_codigo"] == "paciente_desconocido"

    resp_conflict = client.post(
        "/eventos",
        json={
            "event_id": "EV-UNK",
            "paciente_id": "PAC-UNK",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T10:05",
            "categoria": 3,
        },
    )
    assert resp_conflict.status_code == 422
    assert resp_conflict.json()["motivo_codigo"] == "duplicado_inconsistente"

    with abrir_conexion(db_path) as conn:
        rows = conn.execute(
            "SELECT resultado, motivo_codigo FROM evento_recibido "
            "WHERE event_id = 'EV-UNK' ORDER BY id;"
        ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("rechazado", "paciente_desconocido"),
        ("rechazado", "duplicado_inconsistente"),
    ]


def test_should_process_batch_independently_and_audit_all_items(tmp_path: Path) -> None:
    """Verify POST /eventos/lote processes and audits valid, duplicate, and rejected items."""
    client, db_path = _make_client(tmp_path)

    batch = {
        "eventos": [
            {
                "event_id": "EV-B1",
                "paciente_id": "PAC-B1",
                "tipo": "llegada",
                "fecha_hora": "2026-12-17T10:00",
            },
            {
                "event_id": "EV-B1",
                "paciente_id": "PAC-B1",
                "tipo": "llegada",
                "fecha_hora": "2026-12-17T10:00",
            },
            {
                "event_id": "EV-B2",
                "paciente_id": "PAC-MISSING",
                "tipo": "triage",
                "fecha_hora": "2026-12-17T10:01",
                "categoria": 2,
            },
        ]
    }
    resp = client.post("/eventos/lote", json=batch)
    assert resp.status_code == 200
    body = resp.json()
    assert body["recibidos"] == 3
    assert body["aceptados"] == 1
    assert body["duplicados"] == 1
    assert len(body["rechazados"]) == 1
    assert body["rechazados"][0]["event_id"] == "EV-B2"
    assert body["rechazados"][0]["motivo_codigo"] == "paciente_desconocido"

    with abrir_conexion(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM evento_recibido;").fetchone()[0]
    assert count == 3
