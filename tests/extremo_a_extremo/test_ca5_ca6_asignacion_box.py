"""End-to-end CA5 and CA6 against the simulated bed system (HU-05-02)."""

import socket
import threading
from datetime import datetime
from pathlib import Path

import httpx
import uvicorn
from fastapi.testclient import TestClient

from simulador_camas.app import create_app as create_simulador
from simulador_camas.config import SimuladorConfig
from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.camas.conector_http import ConectorCamasHTTP

CORTE = datetime(2026, 12, 16, 11, 5)


class _Simulador:
    """Fast-mode bed simulator bound to an ephemeral local port."""

    def __init__(self, cantidad_boxes: int = 8) -> None:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = int(sock.getsockname()[1])
        self.base_url = f"http://127.0.0.1:{self.port}"
        app = create_simulador(
            SimuladorConfig(
                _env_file=None,
                MODO_RAPIDO=True,
                SEMILLA=1,
                PROB_FALLO=0.0,
                LATENCIA_MAX_SEG=0.0,
                CANTIDAD_BOXES=cantidad_boxes,
            )
        )
        self._server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning")
        )
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def start(self) -> None:
        self._thread.start()
        for _ in range(50):
            try:
                httpx.get(f"{self.base_url}/estado", timeout=0.2)
                return
            except httpx.HTTPError:
                self._thread.join(0.05)
        raise RuntimeError("bed simulator did not start")

    def close(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=5)


def _urgencia(tmp_path: Path, base_url: str, *, timeout_seg: float) -> TestClient:
    db_path = tmp_path / "ca_box.db"
    config = UrgenciaConfig(
        _env_file=None,
        URGENCIA_BD=db_path,
        URL_CAMAS=base_url,
        CAMAS_TIMEOUT_SEG=timeout_seg,
        EVALUACION_AUTONOMA_HABILITADA=False,
    )
    app = create_app(config, reloj=RelojFijo(CORTE))
    app.state.conector = ConectorCamasHTTP(base_url, timeout_seg=timeout_seg)
    return TestClient(app)


def _encolar(client: TestClient, paciente_id: str, event_id: str, categoria: int) -> None:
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


def test_should_assign_one_box_after_two_503_responses_ca5(tmp_path: Path) -> None:
    """CA5: two transient failures then one box, three attempts, patient stays in queue."""
    simulador = _Simulador()
    simulador.start()
    try:
        control = httpx.post(
            f"{simulador.base_url}/control",
            json={"fallos_consecutivos": 2},
            timeout=2,
        )
        assert control.status_code == 200
        client = _urgencia(tmp_path, simulador.base_url, timeout_seg=3.0)
        _encolar(client, "PAC-201", "EV-0005", 3)

        resp = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["estado"] == "asignado"
        assert body["clave"] == "box:PAC-201:EV-0005"
        assert body["intentos"] == 3
        assert body["box"]

        cola = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
        assert cola.status_code == 200
        paciente = next(item for item in cola.json()["cola"] if item["paciente_id"] == "PAC-201")
        assert paciente["estado_box"] == "BOX_ASIGNADO"
        assert paciente["box"] == body["box"]

        estado = httpx.get(f"{simulador.base_url}/estado", timeout=2)
        assert estado.status_code == 200
        claves = [fila["clave"] for fila in estado.json()["asignaciones"]]
        assert claves.count("box:PAC-201:EV-0005") == 1
    finally:
        simulador.close()


def test_should_leave_patient_pending_when_delay_exceeds_timeout_ca6(tmp_path: Path) -> None:
    """CA6: delayed failures time out three times and keep the patient queued.

    A successful attempt stores the box before sleeping, so the next call would be
    idempotent. Forcing those delayed attempts to fail leaves no stored box, and the
    client observes timeout because fast-mode sleep (0.3s) exceeds the 0.2s limit.
    """
    simulador = _Simulador()
    simulador.start()
    try:
        control = httpx.post(
            f"{simulador.base_url}/control",
            json={"fallos_consecutivos": 3, "retardo_seg": 3},
            timeout=2,
        )
        assert control.status_code == 200
        client = _urgencia(tmp_path, simulador.base_url, timeout_seg=0.2)
        _encolar(client, "PAC-201", "EV-0005", 3)

        resp = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["estado"] == "pendiente_de_box"
        assert body["box"] is None
        assert body["intentos"] == 3
        assert body["ultimo_error"] == "timeout"

        cola = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
        assert cola.status_code == 200
        paciente = next(item for item in cola.json()["cola"] if item["paciente_id"] == "PAC-201")
        assert paciente["estado_box"] == "PENDIENTE_DE_BOX"

        alertas = client.get(
            "/alertas",
            params={"tipo": "pendiente_de_box", "paciente_id": "PAC-201"},
        )
        assert alertas.status_code == 200
        assert alertas.json()["total"] == 1
    finally:
        simulador.close()


def test_should_leave_second_episode_pending_when_pool_has_one_box(tmp_path: Path) -> None:
    """A one-box pool confirms the first episode and leaves the second box_ocupado."""
    simulador = _Simulador(cantidad_boxes=1)
    simulador.start()
    try:
        client = _urgencia(tmp_path, simulador.base_url, timeout_seg=3.0)
        _encolar(client, "PAC-A", "EV-A", 2)
        _encolar(client, "PAC-B", "EV-B", 3)

        primero = client.post("/asignaciones-box", json={"paciente_id": "PAC-A"})
        segundo = client.post("/asignaciones-box", json={"paciente_id": "PAC-B"})

        assert primero.status_code == 201, primero.text
        assert primero.json()["box"] == "BOX-1"
        assert segundo.status_code == 200, segundo.text
        assert segundo.json()["estado"] == "pendiente_de_box"
        assert segundo.json()["ultimo_error"] == "box_ocupado"
        assert segundo.json()["box"] is None

        cola = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
        assert cola.status_code == 200
        por_id = {item["paciente_id"]: item for item in cola.json()["cola"]}
        assert por_id["PAC-A"]["estado_box"] == "BOX_ASIGNADO"
        assert por_id["PAC-A"]["box"] == "BOX-1"
        assert por_id["PAC-B"]["estado_box"] == "PENDIENTE_DE_BOX"
        assert por_id["PAC-B"]["box"] is None
    finally:
        simulador.close()
