"""HTTP contract for the simulated bed system."""

import json
import logging
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from simulador_camas.app import create_app
from simulador_camas.config import SimuladorConfig


def _client(**overrides: object) -> TestClient:
    values: dict[str, object] = {
        "SEMILLA": 1,
        "MODO_RAPIDO": False,
        "CANTIDAD_BOXES": 8,
        "PROB_FALLO": 0.0,
        "LATENCIA_MAX_SEG": 0.0,
    }
    values.update(overrides)
    app = create_app(SimuladorConfig(_env_file=None, **values), dormir=lambda _segundos: None)
    return TestClient(app)


def test_should_return_box_when_asignar_succeeds(caplog: pytest.LogCaptureFixture) -> None:
    """Verify POST /asignar returns the official payload and one log record."""
    client = _client()

    with caplog.at_level(logging.INFO, logger="simulador_camas"):
        respuesta = client.post("/asignar", json={"paciente_id": "PAC-201", "clave": "clave-a"})

    assert respuesta.status_code == 200
    assert respuesta.json() == {"paciente_id": "PAC-201", "box": "BOX-1"}
    registros = [json.loads(record.message) for record in caplog.records]
    assert registros == [
        {
            "componente": "simulador_camas",
            "clave": "clave-a",
            "paciente_id": "PAC-201",
            "resultado": "ok",
            "box": "BOX-1",
            "latencia_ms": 0,
        }
    ]


def test_should_reject_asignar_when_clave_is_missing() -> None:
    """Verify a missing clave returns solicitud_invalida and stores nothing."""
    client = _client()

    respuesta = client.post("/asignar", json={"paciente_id": "PAC-201"})

    assert respuesta.status_code == 422
    assert respuesta.json() == {"error": "solicitud_invalida"}
    assert client.get("/estado").json() == {"asignaciones": []}


def test_should_list_assignments_in_storage_order() -> None:
    """Verify GET /estado is empty and then lists successful rows in order."""
    client = _client()

    assert client.get("/estado").json() == {"asignaciones": []}
    client.post("/asignar", json={"paciente_id": "PAC-201", "clave": "clave-a"})
    client.post("/asignar", json={"paciente_id": "PAC-202", "clave": "clave-b"})

    assert client.get("/estado").json() == {
        "asignaciones": [
            {"clave": "clave-a", "paciente_id": "PAC-201", "box": "BOX-1"},
            {"clave": "clave-b", "paciente_id": "PAC-202", "box": "BOX-2"},
        ]
    }


def test_should_echo_control_and_keep_omitted_delay() -> None:
    """Verify control echoes applied state and an omitted delay stays in place."""
    client = _client()

    aplicado = client.post("/control", json={"fallos_consecutivos": 2, "retardo_seg": 1.5})
    omitido = client.post("/control", json={"fallos_consecutivos": 0})

    assert aplicado.status_code == 200
    assert aplicado.json() == {"fallos_consecutivos": 2, "retardo_seg": 1.5}
    assert omitido.status_code == 200
    assert omitido.json()["retardo_seg"] == 1.5
    assert omitido.json()["fallos_consecutivos"] == 0


def test_should_clear_delay_when_retardo_is_null() -> None:
    """Verify a JSON null retardo_seg clears the override."""
    client = _client()

    client.post("/control", json={"retardo_seg": 2})
    respuesta = client.post("/control", json={"retardo_seg": None})

    assert respuesta.status_code == 200
    assert respuesta.json()["retardo_seg"] is None


def test_should_reject_negative_control_value() -> None:
    """Verify a negative failure count returns HTTP 422 and keeps prior state."""
    client = _client()
    client.post("/control", json={"retardo_seg": 3})

    respuesta = client.post("/control", json={"fallos_consecutivos": -1})
    estado = client.post("/control", json={})

    assert respuesta.status_code == 422
    assert estado.json()["retardo_seg"] == 3
    assert estado.json()["fallos_consecutivos"] == 0


def test_should_assign_without_opening_sqlite(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify assignment uses simulator state and does not open the emergency database."""

    def rechazar(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("simulator opened sqlite")

    monkeypatch.setattr(sqlite3, "connect", rechazar)
    client = _client()

    respuesta = client.post("/asignar", json={"paciente_id": "PAC-201", "clave": "clave-a"})

    assert respuesta.status_code == 200


def test_should_bind_loopback_when_module_entrypoint_starts() -> None:
    """Verify the simulator process listens on 127.0.0.1 port 8001."""
    entrada = Path("src/simulador_camas/__main__.py").read_text(encoding="utf-8")

    assert 'host="127.0.0.1"' in entrada
    assert "port=8001" in entrada
