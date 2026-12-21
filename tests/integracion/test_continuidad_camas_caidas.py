"""HU-05-04A: ingest and queue continue when the bed system refuses connections."""

import socket
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.camas.conector_http import ConectorCamasHTTP

CORTE = datetime(2026, 12, 16, 11, 5)


def _puerto_cerrado() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        puerto = int(sock.getsockname()[1])
    return f"http://127.0.0.1:{puerto}"


def _client(
    tmp_path: Path, base_url: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, Path, dict[str, int]]:
    counts = {"asignar": 0, "estado": 0}
    original_asignar = ConectorCamasHTTP.asignar_box
    original_estado = ConectorCamasHTTP.consultar_estado

    def asignar(self: ConectorCamasHTTP, *args: Any, **kwargs: Any) -> Any:
        counts["asignar"] += 1
        return original_asignar(self, *args, **kwargs)

    def estado(self: ConectorCamasHTTP) -> Any:
        counts["estado"] += 1
        return original_estado(self)

    monkeypatch.setattr(ConectorCamasHTTP, "asignar_box", asignar)
    monkeypatch.setattr(ConectorCamasHTTP, "consultar_estado", estado)

    db_path = tmp_path / "continuidad.db"
    config = UrgenciaConfig(
        _env_file=None,
        URGENCIA_BD=db_path,
        URL_CAMAS=base_url,
        CAMAS_TIMEOUT_SEG=0.2,
        EVALUACION_AUTONOMA_HABILITADA=False,
    )
    app = create_app(config, reloj=RelojFijo(CORTE))
    app.state.conector = ConectorCamasHTTP(base_url, timeout_seg=0.2)
    return TestClient(app), db_path, counts


def _encolar(
    client: TestClient, paciente_id: str, event_id: str, categoria: int
) -> None:
    llegada = client.post(
        "/eventos",
        json={
            "event_id": f"{event_id}-L",
            "paciente_id": paciente_id,
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T10:00",
        },
    )
    triage = client.post(
        "/eventos",
        json={
            "event_id": event_id,
            "paciente_id": paciente_id,
            "tipo": "triage",
            "fecha_hora": "2026-12-16T10:05",
            "categoria": categoria,
        },
    )
    assert llegada.status_code == 201, llegada.text
    assert triage.status_code == 201, triage.text


def _resultados(db_path: Path, paciente_id: str) -> list[str]:
    with sqlite3.connect(db_path) as conn:
        filas = conn.execute(
            "SELECT resultado FROM evento_recibido WHERE paciente_id = ? ORDER BY id",
            (paciente_id,),
        ).fetchall()
    return [str(fila[0]) for fila in filas]


def test_should_ingest_and_query_queue_when_bed_system_refuses_connections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """POST /eventos and GET /cola stay available with no bed listener (HU-05-04A)."""
    client, db_path, counts = _client(tmp_path, _puerto_cerrado(), monkeypatch)
    _encolar(client, "PAC-201", "EV-0005", 3)

    cola = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
    assert cola.status_code == 200, cola.text
    pacientes = [item["paciente_id"] for item in cola.json()["cola"]]
    assert "PAC-201" in pacientes
    assert _resultados(db_path, "PAC-201") == ["aceptado", "aceptado"]
    assert counts == {"asignar": 0, "estado": 0}


def test_should_leave_named_patient_pending_without_reverting_other_episode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Assignment against a closed port is pending; other patients stay accepted."""
    client, db_path, counts = _client(tmp_path, _puerto_cerrado(), monkeypatch)
    _encolar(client, "PAC-201", "EV-0005", 3)
    _encolar(client, "PAC-202", "EV-0006", 4)

    resp = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["estado"] == "pendiente_de_box"
    assert body["box"] is None
    assert body["intentos"] == 3
    assert body["clave"] == "box:PAC-201:EV-0005"
    assert counts["asignar"] == 3
    assert counts["estado"] == 0

    cola = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
    assert cola.status_code == 200, cola.text
    por_id = {item["paciente_id"]: item for item in cola.json()["cola"]}
    assert por_id["PAC-201"]["estado_box"] == "PENDIENTE_DE_BOX"
    assert por_id["PAC-202"]["estado_box"] == "SIN_ASIGNAR"

    alertas = client.get(
        "/alertas",
        params={"tipo": "pendiente_de_box", "paciente_id": "PAC-201"},
    )
    assert alertas.status_code == 200
    assert alertas.json()["total"] == 1
    assert _resultados(db_path, "PAC-201") == ["aceptado", "aceptado"]
    assert _resultados(db_path, "PAC-202") == ["aceptado", "aceptado"]
    assert counts["estado"] == 0


def test_should_accept_inicio_atencion_after_pending_without_calling_beds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """inicio_atencion after pending close follows lifecycle and does not call camas."""
    client, db_path, counts = _client(tmp_path, _puerto_cerrado(), monkeypatch)
    _encolar(client, "PAC-201", "EV-0005", 3)

    pendiente = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
    assert pendiente.status_code == 200, pendiente.text
    assert pendiente.json()["estado"] == "pendiente_de_box"
    assert counts["asignar"] == 3

    inicio = client.post(
        "/eventos",
        json={
            "event_id": "EV-0005-I",
            "paciente_id": "PAC-201",
            "tipo": "inicio_atencion",
            "fecha_hora": "2026-12-16T10:20",
            "box": "BOX-9",
        },
    )
    assert inicio.status_code == 201, inicio.text
    assert inicio.json()["estado"] == "EN_ATENCION"
    assert counts["asignar"] == 3
    assert counts["estado"] == 0
    assert _resultados(db_path, "PAC-201") == ["aceptado", "aceptado", "aceptado"]

    cola = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
    assert cola.status_code == 200, cola.text
    assert "PAC-201" not in [item["paciente_id"] for item in cola.json()["cola"]]

    posterior = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
    assert posterior.status_code == 409, posterior.text
    assert posterior.json()["error"]["codigo"] == "paciente_no_en_cola"
    assert counts["asignar"] == 3
    assert counts["estado"] == 0
