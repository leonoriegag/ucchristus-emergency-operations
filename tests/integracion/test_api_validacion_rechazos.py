"""Integration tests for HU-01-02 HTTP event validation, rejection codes, and non-mutation."""

from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import abrir_conexion


def _make_client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "urgencia_validacion.db"
    config = UrgenciaConfig(URGENCIA_BD=db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0, 0))
    app = create_app(config=config, reloj=reloj)
    return TestClient(app), db_path


def test_should_return_201_on_accepted_event_and_422_on_all_rejection_codes(tmp_path: Path) -> None:
    """Verify 201 on accepted POST /eventos and 422 on all rejections without state mutation."""
    client, db_path = _make_client(tmp_path)

    # 1. Unknown patient -> 422 paciente_desconocido
    r_unk = client.post(
        "/eventos",
        json={
            "event_id": "EV-UNK-1",
            "paciente_id": "PAC-1",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T10:00",
            "categoria": 3,
        },
    )
    assert r_unk.status_code == 422
    assert r_unk.json()["motivo_codigo"] == "paciente_desconocido"

    # 2. Valid llegada -> 201 Created
    r_llegada = client.post(
        "/eventos",
        json={
            "event_id": "EV-LLEG-1",
            "paciente_id": "PAC-1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:00",
        },
    )
    assert r_llegada.status_code == 201
    assert r_llegada.json()["estado"] == "REGISTRADO"

    # 3. Repeated llegada on open episode -> 422 llegada_repetida
    r_rep = client.post(
        "/eventos",
        json={
            "event_id": "EV-LLEG-2",
            "paciente_id": "PAC-1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:02",
        },
    )
    assert r_rep.status_code == 422
    assert r_rep.json()["motivo_codigo"] == "llegada_repetida"

    # 4. Non-monotonic timestamp -> 422 tiempo_no_monotonico
    r_old = client.post(
        "/eventos",
        json={
            "event_id": "EV-OLD-1",
            "paciente_id": "PAC-1",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T09:59",
            "categoria": 2,
        },
    )
    assert r_old.status_code == 422
    assert r_old.json()["motivo_codigo"] == "tiempo_no_monotonico"

    # 5. Invalid transition (inicio_atencion from REGISTRADO) -> 422 transicion_invalida
    r_tr = client.post(
        "/eventos",
        json={
            "event_id": "EV-TR-1",
            "paciente_id": "PAC-1",
            "tipo": "inicio_atencion",
            "fecha_hora": "2026-12-17T10:05",
            "box": "BOX-1",
        },
    )
    assert r_tr.status_code == 422
    assert r_tr.json()["motivo_codigo"] == "transicion_invalida"

    # 6. Event-level payload_invalido cases (invalid tipo, fecha_hora, categoria, box)
    for bad_ev in [
        {
            "event_id": "EV-BAD-TIPO",
            "paciente_id": "PAC-1",
            "tipo": "otro",
            "fecha_hora": "2026-12-17T10:06",
        },
        {
            "event_id": "EV-BAD-FECHA",
            "paciente_id": "PAC-1",
            "tipo": "triage",
            "fecha_hora": "2026/12/17 10:06",
            "categoria": 3,
        },
        {
            "event_id": "EV-BAD-CAT",
            "paciente_id": "PAC-1",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T10:06",
            "categoria": 9,
        },
        {
            "event_id": "EV-BAD-BOX",
            "paciente_id": "PAC-1",
            "tipo": "inicio_atencion",
            "fecha_hora": "2026-12-17T10:06",
            "box": "",
        },
    ]:
        r_bad = client.post("/eventos", json=bad_ev)
        assert r_bad.status_code == 422
        assert r_bad.json()["motivo_codigo"] == "payload_invalido"

    # Verify paciente & cambio_estado were NOT mutated by any of the rejections
    with abrir_conexion(db_path) as conn:
        pac = conn.execute(
            "SELECT estado, episodio, ultimo_evento_en FROM paciente WHERE paciente_id = 'PAC-1';"
        ).fetchone()
        cambios = conn.execute(
            "SELECT COUNT(*) FROM cambio_estado WHERE paciente_id = 'PAC-1';"
        ).fetchone()[0]
        rechazados = conn.execute(
            "SELECT COUNT(*) FROM evento_recibido WHERE resultado = 'rechazado';"
        ).fetchone()[0]

    assert tuple(pac) == ("REGISTRADO", 1, "2026-12-17T10:00")
    assert cambios == 1
    assert rechazados == 8


def test_should_audit_and_report_all_rejected_items_in_lote(tmp_path: Path) -> None:
    """Verify POST /eventos/lote isolates transactions and reports missing-id items."""
    client, db_path = _make_client(tmp_path)

    resp = client.post(
        "/eventos/lote",
        json={
            "eventos": [
                {
                    "event_id": "L-1",
                    "paciente_id": "PAC-L1",
                    "tipo": "llegada",
                    "fecha_hora": "2026-12-17T10:00",
                },
                {
                    "event_id": "L-2",
                    "tipo": "llegada",
                    "fecha_hora": "2026-12-17T10:01",
                },
                {
                    "event_id": "L-3",
                    "paciente_id": "PAC-L1",
                    "tipo": "inicio_atencion",
                    "fecha_hora": "2026-12-17T10:02",
                    "box": "BOX-1",
                },
            ]
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["recibidos"] == 3
    assert body["aceptados"] == 1
    assert body["duplicados"] == 0
    assert [r["motivo_codigo"] for r in body["rechazados"]] == [
        "payload_invalido",
        "transicion_invalida",
    ]

    with abrir_conexion(db_path) as conn:
        pac = conn.execute(
            "SELECT estado FROM paciente WHERE paciente_id = 'PAC-L1';"
        ).fetchone()
    assert pac["estado"] == "REGISTRADO"
