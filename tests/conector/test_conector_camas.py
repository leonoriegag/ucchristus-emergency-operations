"""Connector tests for ConectorCamasHTTP using httpx.MockTransport."""

import json
import time

import httpx
import pytest

from urgencia.dominio.puertos import ConectorCamas, ErrorConectorCamas, EstadoIntentoCamas
from urgencia.infraestructura.camas.conector_http import ConectorCamasHTTP


def test_should_return_ok_and_box_when_post_asignar_succeeds() -> None:
    """Verify POST /asignar sends expected payload and parses box on HTTP 200."""
    captured_payloads: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/asignar"
        captured_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={"paciente_id": "PAC-201", "box": "BOX-3"},
        )

    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=3.0,
        transport=httpx.MockTransport(handler),
    )

    resultado = conector.asignar_box("PAC-201", "box:PAC-201:EV-1")

    assert isinstance(conector, ConectorCamas)
    assert captured_payloads == [{"paciente_id": "PAC-201", "clave": "box:PAC-201:EV-1"}]
    assert resultado.estado == EstadoIntentoCamas.OK
    assert resultado.box == "BOX-3"
    assert resultado.codigo_http == 200
    assert resultado.latencia_ms >= 0


def test_should_measure_latency_when_response_is_delayed() -> None:
    """Verify latencia_ms reflects simulated transport delay."""

    def handler(request: httpx.Request) -> httpx.Response:
        time.sleep(0.02)
        return httpx.Response(200, json={"paciente_id": "PAC-201", "box": "BOX-2"})

    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=1.0,
        transport=httpx.MockTransport(handler),
    )

    resultado = conector.asignar_box("PAC-201", "box:PAC-201:EV-2")

    assert resultado.estado == EstadoIntentoCamas.OK
    assert resultado.latencia_ms >= 10


def test_should_classify_timeout_when_request_exceeds_timeout() -> None:
    """Verify httpx.ReadTimeout maps to EstadoIntentoCamas.TIMEOUT."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=0.1,
        transport=httpx.MockTransport(handler),
    )

    resultado = conector.asignar_box("PAC-201", "box:PAC-201:EV-3")

    assert resultado.estado == EstadoIntentoCamas.TIMEOUT
    assert resultado.box is None
    assert resultado.codigo_http is None


def test_should_classify_connection_error_when_network_fails() -> None:
    """Verify httpx.ConnectError maps to EstadoIntentoCamas.ERROR_CONEXION."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=1.0,
        transport=httpx.MockTransport(handler),
    )

    resultado = conector.asignar_box("PAC-201", "box:PAC-201:EV-4")

    assert resultado.estado == EstadoIntentoCamas.ERROR_CONEXION
    assert resultado.box is None


def test_should_classify_http_503_5xx_and_4xx_responses() -> None:
    """Verify 503, other 5xx, and 4xx responses are classified distinctly."""
    statuses = [503, 502, 422]
    idx = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal idx
        status = statuses[idx]
        idx += 1
        return httpx.Response(status, json={"detail": "error"})

    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=1.0,
        transport=httpx.MockTransport(handler),
    )

    r_503 = conector.asignar_box("PAC-201", "k1")
    r_502 = conector.asignar_box("PAC-201", "k2")
    r_422 = conector.asignar_box("PAC-201", "k3")

    assert r_503.estado == EstadoIntentoCamas.HTTP_503
    assert r_503.codigo_http == 503
    assert r_502.estado == EstadoIntentoCamas.HTTP_5XX
    assert r_502.codigo_http == 502
    assert r_422.estado == EstadoIntentoCamas.HTTP_4XX
    assert r_422.codigo_http == 422


def test_should_classify_invalid_payload_when_200_missing_box_or_bad_json() -> None:
    """Verify HTTP 200 with invalid JSON or missing box maps to RESPUESTA_INVALIDA."""
    responses = [
        httpx.Response(200, content=b"not-json"),
        httpx.Response(200, json={"paciente_id": "PAC-201"}),
        httpx.Response(200, json={"paciente_id": "PAC-201", "box": ""}),
    ]
    idx = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal idx
        resp = responses[idx]
        idx += 1
        return resp

    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=1.0,
        transport=httpx.MockTransport(handler),
    )

    for key in ("k1", "k2", "k3"):
        res = conector.asignar_box("PAC-201", key)
        assert res.estado == EstadoIntentoCamas.RESPUESTA_INVALIDA
        assert res.codigo_http == 200
        assert res.box is None


def test_should_preserve_idempotency_on_late_response_after_timeout() -> None:
    """Simulate server completing assignment despite client timeout, then returning same box."""
    server_assignments: dict[str, tuple[str, str]] = {}
    attempt = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempt
        if request.method == "GET" and request.url.path == "/estado":
            items = [
                {"clave": k, "paciente_id": pid, "box": box}
                for k, (pid, box) in server_assignments.items()
            ]
            return httpx.Response(200, json={"asignaciones": items})

        body = json.loads(request.content.decode("utf-8"))
        clave = body["clave"]
        paciente_id = body["paciente_id"]
        attempt += 1

        if clave not in server_assignments:
            server_assignments[clave] = (paciente_id, "BOX-7")

        if attempt == 1:
            raise httpx.ReadTimeout("Client timed out while server committed", request=request)

        assigned_pid, assigned_box = server_assignments[clave]
        return httpx.Response(200, json={"paciente_id": assigned_pid, "box": assigned_box})

    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=0.5,
        transport=httpx.MockTransport(handler),
    )

    first = conector.asignar_box("PAC-301", "box:PAC-301:EV-9")
    second = conector.asignar_box("PAC-301", "box:PAC-301:EV-9")
    estado = conector.consultar_estado()

    assert first.estado == EstadoIntentoCamas.TIMEOUT
    assert second.estado == EstadoIntentoCamas.OK
    assert second.box == "BOX-7"
    assert len(estado) == 1
    assert estado[0].clave == "box:PAC-301:EV-9"
    assert estado[0].box == "BOX-7"


def test_should_classify_mismatched_paciente_id_as_respuesta_invalida() -> None:
    """Verify HTTP 200 with a different paciente_id is rejected as RESPUESTA_INVALIDA."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"paciente_id": "PAC-OTHER", "box": "BOX-1"})

    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=1.0,
        transport=httpx.MockTransport(handler),
    )

    res = conector.asignar_box("PAC-201", "box:PAC-201:EV-10")

    assert res.estado == EstadoIntentoCamas.RESPUESTA_INVALIDA
    assert res.box is None
    assert res.codigo_http == 200


def test_should_parse_dict_asignaciones_and_wrap_errors_on_consultar_estado() -> None:
    """Verify GET /estado parses dict payloads and wraps HTTP/timeout/JSON errors."""

    def dict_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"asignaciones": {"k1": {"paciente_id": "PAC-1", "box": "BOX-1"}}},
        )

    conector_ok = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        transport=httpx.MockTransport(dict_handler),
    )
    items = conector_ok.consultar_estado()
    assert len(items) == 1
    assert items[0].clave == "k1"
    assert items[0].box == "BOX-1"

    for exc_or_resp, expected_code in [
        (httpx.ReadTimeout("timeout"), "camas_timeout"),
        (httpx.ConnectError("down"), "camas_error_conexion"),
        (httpx.Response(503), "camas_http_error"),
        (httpx.Response(200, content=b"bad-json"), "camas_respuesta_invalida"),
    ]:

        def err_handler(request: httpx.Request, item=exc_or_resp) -> httpx.Response:
            if isinstance(item, Exception):
                raise item
            return item

        conector_err = ConectorCamasHTTP(
            base_url="http://localhost:8001",
            transport=httpx.MockTransport(err_handler),
        )
        with pytest.raises(ErrorConectorCamas) as exc_info:
            conector_err.consultar_estado()
        assert exc_info.value.codigo == expected_code


class _TransporteASGISincrono(httpx.BaseTransport):
    """Run httpx.ASGITransport from the synchronous bed connector."""

    def __init__(self, app: object) -> None:
        self._transporte = httpx.ASGITransport(app=app)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        import anyio

        async def enviar() -> httpx.Response:
            respuesta = await self._transporte.handle_async_request(request)
            cuerpo = await respuesta.aread()
            return httpx.Response(
                status_code=respuesta.status_code,
                headers=respuesta.headers,
                content=cuerpo,
            )

        return anyio.run(enviar)


def test_should_keep_one_assignment_when_connector_calls_simulator_app() -> None:
    """Verify ConectorCamasHTTP sees one box for a repeated clave on the real simulator."""
    from simulador_camas.app import create_app
    from simulador_camas.config import SimuladorConfig

    app = create_app(
        SimuladorConfig(
            _env_file=None,
            SEMILLA=1,
            PROB_FALLO=0.0,
            LATENCIA_MAX_SEG=0.0,
            MODO_RAPIDO=False,
            CANTIDAD_BOXES=8,
        ),
        dormir=lambda _segundos: None,
    )
    conector = ConectorCamasHTTP(
        base_url="http://simulador",
        timeout_seg=3.0,
        transport=_TransporteASGISincrono(app),
    )

    primero = conector.asignar_box("PAC-201", "clave-a")
    segundo = conector.asignar_box("PAC-201", "clave-a")
    estado = conector.consultar_estado()

    assert primero.estado == EstadoIntentoCamas.OK
    assert primero.box == "BOX-1"
    assert segundo.estado == EstadoIntentoCamas.OK
    assert segundo.box == "BOX-1"
    assert len(estado) == 1
    assert estado[0].clave == "clave-a"
    assert estado[0].paciente_id == "PAC-201"
    assert estado[0].box == "BOX-1"
