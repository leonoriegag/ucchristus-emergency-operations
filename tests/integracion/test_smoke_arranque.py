"""Startup, configuration, and HTTP smoke tests for RT-01."""

from pathlib import Path

import pytest
from pydantic import ValidationError


def test_should_load_default_settings_when_env_is_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify default configuration values for urgencia and simulador_camas."""
    # Arrange
    for var in (
        "URGENCIA_BD",
        "URL_CAMAS",
        "CAMAS_TIMEOUT_SEG",
        "CAMAS_REINTENTOS_MAX",
        "RUTA_TIEMPOS_OBJETIVO",
        "SATURACION_UMBRAL_C3",
        "SATURACION_VENTANA_MIN",
        "SEMILLA",
        "MODO_RAPIDO",
        "CANTIDAD_BOXES",
        "PROB_FALLO",
        "LATENCIA_MAX_SEG",
    ):
        monkeypatch.delenv(var, raising=False)

    from simulador_camas.config import SimuladorConfig
    from urgencia.config import UrgenciaConfig

    # Act
    urgencia_cfg = UrgenciaConfig(_env_file=None)
    simulador_cfg = SimuladorConfig(_env_file=None)

    # Assert
    assert urgencia_cfg.URGENCIA_BD == Path("data/urgencia.db")
    assert urgencia_cfg.URL_CAMAS == "http://localhost:8001"
    assert urgencia_cfg.CAMAS_TIMEOUT_SEG == 3.0
    assert urgencia_cfg.CAMAS_REINTENTOS_MAX == 2
    assert urgencia_cfg.RUTA_TIEMPOS_OBJETIVO == Path("05_urgencia/tiempos_objetivo.json")
    assert urgencia_cfg.SATURACION_UMBRAL_C3 == 5
    assert urgencia_cfg.SATURACION_VENTANA_MIN == 60
    assert urgencia_cfg.tiempos_objetivo == {"C1": 0, "C2": 10, "C3": 60, "C4": 120, "C5": 240}

    assert simulador_cfg.SEMILLA is None
    assert simulador_cfg.MODO_RAPIDO is False
    assert simulador_cfg.CANTIDAD_BOXES == 8
    assert simulador_cfg.PROB_FALLO == pytest.approx(0.2)
    assert simulador_cfg.LATENCIA_MAX_SEG == pytest.approx(6.0)


def test_should_reject_invalid_settings_when_constraints_fail(tmp_path: Path) -> None:
    """Verify startup validation rejects invalid timeouts, probabilities, and missing files."""
    from simulador_camas.config import SimuladorConfig
    from urgencia.config import UrgenciaConfig

    # Arrange & Act & Assert: negative timeout
    with pytest.raises(ValidationError):
        UrgenciaConfig(_env_file=None, CAMAS_TIMEOUT_SEG=-1)

    # Arrange & Act & Assert: missing target wait-times file
    with pytest.raises(ValidationError):
        UrgenciaConfig(_env_file=None, RUTA_TIEMPOS_OBJETIVO=tmp_path / "missing.json")

    # Arrange & Act & Assert: failure probability out of [0.0, 1.0]
    with pytest.raises(ValidationError):
        SimuladorConfig(_env_file=None, PROB_FALLO=1.5)

    # Arrange & Act & Assert: invalid URL_CAMAS scheme or whitespace
    with pytest.raises(ValidationError):
        UrgenciaConfig(_env_file=None, URL_CAMAS="   ")

    # Arrange & Act & Assert: malformed tiempos_objetivo.json (missing 'objetivo')
    malformed = tmp_path / "malformed.json"
    malformed.write_text('{"unidad": "min"}', encoding="utf-8")
    with pytest.raises(ValidationError):
        UrgenciaConfig(_env_file=None, RUTA_TIEMPOS_OBJETIVO=malformed)

    # Arrange & Act & Assert: negative wait time in tiempos_objetivo.json
    negative = tmp_path / "negative.json"
    negative.write_text('{"objetivo": {"C1": -5}}', encoding="utf-8")
    with pytest.raises(ValidationError):
        UrgenciaConfig(_env_file=None, RUTA_TIEMPOS_OBJETIVO=negative)


def test_should_return_ok_when_calling_salud_endpoint(tmp_path: Path) -> None:
    """Verify urgencia FastAPI app boots, migrates DB, and responds 200 on GET /salud."""
    from fastapi.testclient import TestClient

    from urgencia.api.app import create_app
    from urgencia.config import UrgenciaConfig

    # Arrange
    app = create_app(UrgenciaConfig(_env_file=None, URGENCIA_BD=tmp_path / "smoke.db"))
    client = TestClient(app)

    # Act
    response = client.get("/salud")

    # Assert
    assert response.status_code == 200
    assert response.json() == {
        "estado": "ok",
        "version_esquema": 3,
        "ultimo_contacto_camas": None,
    }


def test_should_reject_unknown_patient_when_posting_asignaciones_box(tmp_path: Path) -> None:
    """POST /asignaciones-box is mounted and rejects an unknown patient."""
    from fastapi.testclient import TestClient

    from urgencia.api.app import create_app
    from urgencia.config import UrgenciaConfig

    app = create_app(UrgenciaConfig(_env_file=None, URGENCIA_BD=tmp_path / "smoke.db"))
    client = TestClient(app)

    response = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})

    assert response.status_code == 409
    assert response.json()["error"]["codigo"] == "paciente_desconocido"


def test_should_start_simulador_camas_app_when_initialized() -> None:
    """Verify simulador_camas FastAPI app boots and serves OpenAPI docs."""
    from fastapi.testclient import TestClient

    from simulador_camas.app import create_app
    from simulador_camas.config import SimuladorConfig

    # Arrange
    app = create_app(SimuladorConfig(_env_file=None))
    client = TestClient(app)

    # Act
    response = client.get("/docs")

    # Assert
    assert response.status_code == 200


def test_should_inject_custom_reloj_into_fastapi_app_state(tmp_path: Path) -> None:
    """Verify create_app accepts an injectable Reloj and exposes it on app.state.reloj."""
    from datetime import datetime

    from tests.dobles import RelojFijo
    from urgencia.api.app import create_app
    from urgencia.config import UrgenciaConfig

    reloj_fijo = RelojFijo(datetime(2026, 12, 17, 14, 0))
    app = create_app(
        UrgenciaConfig(_env_file=None, URGENCIA_BD=tmp_path / "clock.db"),
        reloj=reloj_fijo,
    )
    assert app.state.reloj is reloj_fijo
    assert app.state.reloj.ahora() == datetime(2026, 12, 17, 14, 0)
