"""Use-case retries through ConectorCamasHTTP (single POST per adapter call)."""

import json
from datetime import datetime

import httpx

from tests.dobles import RelojFijo, RepositorioEnMemoria
from urgencia.aplicacion.asignacion_camas import ejecutar_llamadas_asignacion_resiliente
from urgencia.dominio.modelos import EpisodioPaciente, EstadoEpisodio
from urgencia.dominio.puertos import EstadoIntentoCamas
from urgencia.infraestructura.camas.conector_http import ConectorCamasHTTP

PACIENTE = "PAC-201"
CLAVE = "box:PAC-201:EV-1"


def _run(handler: object) -> tuple[list[dict[str, str]], object]:
    captured: list[dict[str, str]] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content.decode("utf-8")))
        return handler(request)  # type: ignore[operator, no-any-return]

    repo = RepositorioEnMemoria()
    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id=PACIENTE,
            episodio=1,
            estado=EstadoEpisodio.EN_COLA,
            llegada_en=datetime(2026, 12, 16, 10, 0),
            ultimo_evento_en=datetime(2026, 12, 16, 10, 5),
        )
    )
    conector = ConectorCamasHTTP(
        base_url="http://localhost:8001",
        timeout_seg=0.2,
        transport=httpx.MockTransport(wrapped),
    )
    resultado = ejecutar_llamadas_asignacion_resiliente(
        repo,
        conector,
        RelojFijo(datetime(2026, 12, 16, 11, 5)),
        PACIENTE,
        1,
        CLAVE,
        reintentos_max=2,
    )
    return captured, resultado


def test_should_retry_http_503_then_succeed_with_same_clave() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, json={"paciente_id": PACIENTE, "box": "BOX-3"})

    captured, resultado = _run(handler)
    assert resultado.exito is True
    assert resultado.box == "BOX-3"
    assert captured == [{"paciente_id": PACIENTE, "clave": CLAVE}] * 3


def test_should_retry_read_timeout_then_succeed() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200, json={"paciente_id": PACIENTE, "box": "BOX-1"})

    captured, resultado = _run(handler)
    assert resultado.exito is True
    assert len(captured) == 2
    assert captured[0]["clave"] == CLAVE
    assert captured[1]["clave"] == CLAVE


def test_should_retry_connect_error_then_succeed() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json={"paciente_id": PACIENTE, "box": "BOX-2"})

    captured, resultado = _run(handler)
    assert resultado.exito is True
    assert len(captured) == 2


def test_should_not_retry_http_4xx_and_keep_adapter_single_post_per_call() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="bad")

    captured, resultado = _run(handler)
    assert resultado.exito is False
    assert resultado.ultimo_estado is EstadoIntentoCamas.HTTP_4XX
    assert len(captured) == 1
