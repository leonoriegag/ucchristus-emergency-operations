"""Integration tests for GET /cola endpoint (HU-02)."""

from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import abrir_conexion


def _make_client(
    tmp_path: Path, reloj_inicial: datetime = datetime(2026, 12, 16, 11, 5, 0)
) -> tuple[TestClient, Path, RelojFijo]:
    db_path = tmp_path / "urgencia_cola.db"
    config = UrgenciaConfig(URGENCIA_BD=db_path)
    reloj = RelojFijo(reloj_inicial)
    app = create_app(config=config, reloj=reloj)
    return TestClient(app), db_path, reloj


def _post_evento(client: TestClient, payload: dict[str, object]) -> None:
    resp = client.post("/eventos", json=payload)
    assert resp.status_code == 201, resp.text


def _ev(
    event_id: str,
    paciente_id: str,
    tipo: str,
    fecha_hora: str,
    categoria: int | None = None,
) -> dict[str, object]:
    data: dict[str, object] = {
        "event_id": event_id,
        "paciente_id": paciente_id,
        "tipo": tipo,
        "fecha_hora": fecha_hora,
    }
    if categoria is not None:
        data["categoria"] = categoria
    return data


def test_should_return_ca1_ca2_prioritized_queue_and_exact_schema(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path)

    eventos = [
        _ev("EV-1", "PAC-104", "llegada", "2026-12-16T06:55"),
        _ev("EV-2", "PAC-104", "triage", "2026-12-16T07:00", 4),
        _ev("EV-3", "PAC-101", "llegada", "2026-12-16T09:55"),
        _ev("EV-4", "PAC-101", "triage", "2026-12-16T10:00", 3),
        _ev("EV-5", "PAC-102", "llegada", "2026-12-16T10:01"),
        _ev("EV-6", "PAC-102", "triage", "2026-12-16T10:05", 4),
        _ev("EV-7", "PAC-103", "llegada", "2026-12-16T10:15"),
        _ev("EV-8", "PAC-103", "triage", "2026-12-16T10:20", 2),
    ]
    for ev in eventos:
        _post_evento(client, ev)

    resp = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["referencia"] == "2026-12-16T11:05"
    assert body["total"] == 4
    assert [item["paciente_id"] for item in body["cola"]] == [
        "PAC-103",
        "PAC-104",
        "PAC-101",
        "PAC-102",
    ]
    assert body["cola"][1] == {
        "posicion": 2,
        "paciente_id": "PAC-104",
        "categoria": 4,
        "categoria_efectiva": 3,
        "escalada": True,
        "motivo": "escalada de C4 a C3: espera 245 min > 2 x 120 min",
        "triage_en": "2026-12-16T07:00",
        "espera_min": 245,
        "tiempo_objetivo_min": 120,
        "excedido": True,
        "exceso_min": 125,
        "estado_box": "SIN_ASIGNAR",
        "box": None,
    }


def test_should_use_default_reference_and_reject_past_or_malformed_referencia(
    tmp_path: Path,
) -> None:
    client, _, reloj = _make_client(tmp_path, datetime(2026, 12, 16, 10, 30, 0))
    _post_evento(client, _ev("EV-10", "PAC-1", "llegada", "2026-12-16T11:00"))
    _post_evento(client, _ev("EV-11", "PAC-1", "triage", "2026-12-16T11:05", 3))

    # Default reference uses max(reloj.ahora(), reloj_de_dominio) -> 11:05
    resp_default = client.get("/cola")
    assert resp_default.status_code == 200
    assert resp_default.json()["referencia"] == "2026-12-16T11:05"

    # Advancing operational clock moves default reference forward
    reloj.fijar(datetime(2026, 12, 16, 11, 20, 0))
    resp_later = client.get("/cola")
    assert resp_later.status_code == 200
    assert resp_later.json()["referencia"] == "2026-12-16T11:20"

    # Explicit referencia earlier than reloj_de_dominio -> 422 referencia_pasada
    resp_past = client.get("/cola", params={"referencia": "2026-12-16T11:00"})
    assert resp_past.status_code == 422
    assert resp_past.json()["error"]["codigo"] == "referencia_pasada"

    # Malformed referencia -> 422 payload_invalido
    resp_bad = client.get("/cola", params={"referencia": "invalid"})
    assert resp_bad.status_code == 422
    assert resp_bad.json()["error"]["codigo"] == "payload_invalido"


def test_should_keep_sqlite_unchanged_on_repeated_get_cola_calls(tmp_path: Path) -> None:
    client, db_path, _ = _make_client(tmp_path)
    _post_evento(client, _ev("EV-20", "PAC-20", "llegada", "2026-12-16T06:55"))
    _post_evento(client, _ev("EV-21", "PAC-20", "triage", "2026-12-16T07:00", 4))

    with abrir_conexion(db_path) as conn:
        cambios_before = conn.execute("SELECT COUNT(*) FROM cambio_estado").fetchone()[0]
        alertas_before = conn.execute("SELECT COUNT(*) FROM alerta").fetchone()[0]
        escalada_before = conn.execute(
            "SELECT escalada_a FROM paciente WHERE paciente_id = 'PAC-20'"
        ).fetchone()[0]
        reloj_before = conn.execute("SELECT reloj_de_dominio FROM sistema WHERE id = 1").fetchone()[
            0
        ]

    for _ in range(3):
        resp = client.get("/cola", params={"referencia": "2026-12-16T12:00"})
        assert resp.status_code == 200
        assert resp.json()["cola"][0]["escalada"] is True

    with abrir_conexion(db_path) as conn:
        cambios_after = conn.execute("SELECT COUNT(*) FROM cambio_estado").fetchone()[0]
        alertas_after = conn.execute("SELECT COUNT(*) FROM alerta").fetchone()[0]
        escalada_after = conn.execute(
            "SELECT escalada_a FROM paciente WHERE paciente_id = 'PAC-20'"
        ).fetchone()[0]
        reloj_after = conn.execute("SELECT reloj_de_dominio FROM sistema WHERE id = 1").fetchone()[
            0
        ]

    assert cambios_after == cambios_before
    assert alertas_after == alertas_before
    assert escalada_after == escalada_before is None
    assert reloj_after == reloj_before
