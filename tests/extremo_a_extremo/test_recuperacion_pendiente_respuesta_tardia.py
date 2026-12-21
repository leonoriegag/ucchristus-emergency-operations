"""HU-05-04B reduced: later command recovers a clave bound after last-attempt timeout."""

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
from urgencia.dominio.puertos import AsignacionExterna
from urgencia.infraestructura.camas.conector_http import ConectorCamasHTTP

CORTE = datetime(2026, 12, 16, 11, 5)
CLAVE = "box:PAC-201:EV-0005"


class _ConectorSinEstado(ConectorCamasHTTP):
    """HTTP bed connector that counts GET /estado so recovery must not use it."""

    def __init__(self, base_url: str, timeout_seg: float) -> None:
        super().__init__(base_url, timeout_seg=timeout_seg)
        self.consultas_estado = 0

    def consultar_estado(self) -> list[AsignacionExterna]:
        self.consultas_estado += 1
        return super().consultar_estado()


class _Simulador:
    """Fast-mode bed simulator bound to an ephemeral local port."""

    def __init__(self) -> None:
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


def _urgencia(
    tmp_path: Path, base_url: str, *, timeout_seg: float
) -> tuple[TestClient, _ConectorSinEstado]:
    db_path = tmp_path / "pendiente_tardia.db"
    config = UrgenciaConfig(
        _env_file=None,
        URGENCIA_BD=db_path,
        URL_CAMAS=base_url,
        CAMAS_TIMEOUT_SEG=timeout_seg,
        EVALUACION_AUTONOMA_HABILITADA=False,
    )
    app = create_app(config, reloj=RelojFijo(CORTE))
    conector = _ConectorSinEstado(base_url, timeout_seg)
    app.state.conector = conector
    return TestClient(app), conector


def _encolar(client: TestClient) -> None:
    llegada = client.post(
        "/eventos",
        json={
            "event_id": "EV-0005-L",
            "paciente_id": "PAC-201",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T10:00",
        },
    )
    triage = client.post(
        "/eventos",
        json={
            "event_id": "EV-0005",
            "paciente_id": "PAC-201",
            "tipo": "triage",
            "fecha_hora": "2026-12-16T10:05",
            "categoria": 3,
        },
    )
    assert llegada.status_code == 201, llegada.text
    assert triage.status_code == 201, triage.text


def test_should_recover_same_box_after_last_attempt_timeout_binds_clave(
    tmp_path: Path,
) -> None:
    """Two 503s then a delayed success bind the clave; the next command confirms it."""
    simulador = _Simulador()
    simulador.start()
    try:
        control = httpx.post(
            f"{simulador.base_url}/control",
            json={"fallos_consecutivos": 2, "retardo_seg": 3},
            timeout=2,
        )
        assert control.status_code == 200
        client, conector = _urgencia(tmp_path, simulador.base_url, timeout_seg=0.2)
        _encolar(client)

        primero = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
        assert primero.status_code == 200, primero.text
        body = primero.json()
        assert body["estado"] == "pendiente_de_box"
        assert body["box"] is None
        assert body["clave"] == CLAVE
        assert body["intentos"] == 3

        estado = httpx.get(f"{simulador.base_url}/estado", timeout=2)
        assert estado.status_code == 200
        filas = estado.json()["asignaciones"]
        assert [fila["clave"] for fila in filas] == [CLAVE]
        box_externo = filas[0]["box"]

        cola = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
        assert cola.status_code == 200
        paciente = next(item for item in cola.json()["cola"] if item["paciente_id"] == "PAC-201")
        assert paciente["estado_box"] == "PENDIENTE_DE_BOX"
        assert paciente["box"] is None

        alertas = client.get(
            "/alertas",
            params={"tipo": "pendiente_de_box", "paciente_id": "PAC-201"},
        )
        assert alertas.status_code == 200
        assert alertas.json()["total"] == 1

        segundo = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
        assert segundo.status_code in (200, 201), segundo.text
        recuperado = segundo.json()
        assert recuperado["estado"] == "asignado"
        assert recuperado["box"] == box_externo
        assert recuperado["clave"] == CLAVE

        estado_final = httpx.get(f"{simulador.base_url}/estado", timeout=2)
        assert [fila["clave"] for fila in estado_final.json()["asignaciones"]] == [CLAVE]
        assert estado_final.json()["asignaciones"][0]["box"] == box_externo

        cola_final = client.get("/cola", params={"referencia": "2026-12-16T11:05"})
        paciente_final = next(
            item for item in cola_final.json()["cola"] if item["paciente_id"] == "PAC-201"
        )
        assert paciente_final["estado_box"] == "BOX_ASIGNADO"
        assert paciente_final["box"] == box_externo
        assert (
            client.get(
                "/alertas",
                params={"tipo": "pendiente_de_box", "paciente_id": "PAC-201"},
            ).json()["total"]
            == 1
        )
        assert conector.consultas_estado == 0
    finally:
        simulador.close()
