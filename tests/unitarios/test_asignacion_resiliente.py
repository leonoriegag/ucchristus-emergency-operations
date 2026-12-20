"""Unit tests for application-owned resilient bed-assignment retries (HU-05-01)."""

from datetime import datetime
from typing import Any

import pytest

from tests.dobles import ConectorCamasFalso, RelojFijo, RepositorioEnMemoria
from urgencia.aplicacion.asignacion_camas import (
    ErrorAsignacionCamas,
    ejecutar_llamadas_asignacion_resiliente,
)
from urgencia.dominio.modelos import EpisodioPaciente, EstadoBox, EstadoEpisodio
from urgencia.dominio.puertos import EstadoIntentoCamas, ResultadoAsignacionCamas

PACIENTE = "PAC-201"
EPISODIO = 1
CLAVE = "box:PAC-201:EV-1"
RELOJ_INICIAL = datetime(2026, 12, 16, 11, 5)


def _intento(
    estado: EstadoIntentoCamas,
    *,
    box: str | None = None,
    codigo_http: int | None = None,
) -> ResultadoAsignacionCamas:
    return ResultadoAsignacionCamas(
        estado=estado,
        paciente_id=PACIENTE,
        clave=CLAVE,
        box=box,
        codigo_http=codigo_http,
        latencia_ms=5,
    )


def _episodio() -> EpisodioPaciente:
    return EpisodioPaciente(
        paciente_id=PACIENTE,
        episodio=EPISODIO,
        estado=EstadoEpisodio.EN_COLA,
        llegada_en=datetime(2026, 12, 16, 10, 0),
        ultimo_evento_en=datetime(2026, 12, 16, 10, 5),
        categoria=3,
        triage_en=datetime(2026, 12, 16, 10, 5),
        triage_event_id="EV-1",
        estado_box=EstadoBox.SIN_ASIGNAR,
    )


def _ejecutar(
    camas: ConectorCamasFalso,
    repo: RepositorioEnMemoria | None = None,
    reintentos_max: int = 2,
    conector: Any | None = None,
) -> Any:
    from urgencia.aplicacion.asignacion_camas import ejecutar_llamadas_asignacion_resiliente

    repositorio = repo if repo is not None else RepositorioEnMemoria()
    if repositorio.obtener_episodio(PACIENTE) is None:
        repositorio.guardar_episodio(_episodio())
    reloj = RelojFijo(RELOJ_INICIAL)
    return ejecutar_llamadas_asignacion_resiliente(
        repositorio,
        conector if conector is not None else camas,
        reloj,
        PACIENTE,
        EPISODIO,
        CLAVE,
        reintentos_max=reintentos_max,
    )


def test_should_record_single_ok_attempt_when_first_call_succeeds() -> None:
    """Immediate success must not retry and must keep asignacion_box.box null."""
    repo = RepositorioEnMemoria()
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.OK, box="BOX-3", codigo_http=200)]
    )

    resultado = _ejecutar(camas, repo=repo)

    assert resultado.exito is True
    assert resultado.box == "BOX-3"
    assert resultado.intentos == 1
    assert camas.llamadas == [(PACIENTE, CLAVE)]
    intentos = repo.listar_intentos_asignacion(CLAVE)
    assert len(intentos) == 1
    assert intentos[0].resultado is EstadoIntentoCamas.OK
    asignacion = repo.obtener_asignacion_box(CLAVE)
    assert asignacion is not None
    assert asignacion.box is None
    assert asignacion.estado == "EN_CURSO"


def test_should_retry_once_when_timeout_then_ok() -> None:
    camas = ConectorCamasFalso(
        guion=[
            _intento(EstadoIntentoCamas.TIMEOUT),
            _intento(EstadoIntentoCamas.OK, box="BOX-2", codigo_http=200),
        ]
    )
    resultado = _ejecutar(camas)
    assert resultado.exito is True
    assert resultado.intentos == 2
    assert camas.llamadas == [(PACIENTE, CLAVE), (PACIENTE, CLAVE)]


def test_should_retry_once_when_connection_error_then_ok() -> None:
    camas = ConectorCamasFalso(
        guion=[
            _intento(EstadoIntentoCamas.ERROR_CONEXION),
            _intento(EstadoIntentoCamas.OK, box="BOX-1", codigo_http=200),
        ]
    )
    resultado = _ejecutar(camas)
    assert resultado.exito is True
    assert resultado.intentos == 2


def test_should_succeed_on_third_attempt_when_two_http_503_then_ok() -> None:
    camas = ConectorCamasFalso(
        guion=[
            _intento(EstadoIntentoCamas.HTTP_503, codigo_http=503),
            _intento(EstadoIntentoCamas.HTTP_503, codigo_http=503),
            _intento(EstadoIntentoCamas.OK, box="BOX-8", codigo_http=200),
        ]
    )
    resultado = _ejecutar(camas)
    assert resultado.exito is True
    assert resultado.box == "BOX-8"
    assert resultado.intentos == 3
    assert camas.llamadas == [(PACIENTE, CLAVE)] * 3


def test_should_stop_after_three_timeouts_when_reintentos_max_is_two() -> None:
    repo = RepositorioEnMemoria()
    camas = ConectorCamasFalso(guion=[_intento(EstadoIntentoCamas.TIMEOUT)] * 3)
    resultado = _ejecutar(camas, repo=repo)
    assert resultado.exito is False
    assert resultado.ultimo_estado is EstadoIntentoCamas.TIMEOUT
    assert resultado.intentos == 3
    assert len(camas.llamadas) == 3
    assert [i.numero_intento for i in repo.listar_intentos_asignacion(CLAVE)] == [1, 2, 3]


def test_should_stop_after_three_http_5xx_without_fourth_call() -> None:
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.HTTP_5XX, codigo_http=500)] * 4
    )
    resultado = _ejecutar(camas)
    assert resultado.exito is False
    assert len(camas.llamadas) == 3


def test_should_not_retry_when_first_attempt_is_http_4xx() -> None:
    repo = RepositorioEnMemoria()
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.HTTP_4XX, codigo_http=400)]
    )
    resultado = _ejecutar(camas, repo=repo)
    assert resultado.exito is False
    assert len(camas.llamadas) == 1
    assert repo.listar_intentos_asignacion(CLAVE)[0].resultado is EstadoIntentoCamas.HTTP_4XX


def test_should_not_retry_when_first_attempt_is_respuesta_invalida() -> None:
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.RESPUESTA_INVALIDA, codigo_http=200)]
    )
    resultado = _ejecutar(camas)
    assert resultado.exito is False
    assert len(camas.llamadas) == 1


def test_should_stop_after_timeout_then_http_4xx() -> None:
    camas = ConectorCamasFalso(
        guion=[
            _intento(EstadoIntentoCamas.TIMEOUT),
            _intento(EstadoIntentoCamas.HTTP_4XX, codigo_http=409),
        ]
    )
    resultado = _ejecutar(camas)
    assert resultado.exito is False
    assert len(camas.llamadas) == 2


def test_should_not_retry_when_reintentos_max_is_zero_and_first_is_503() -> None:
    camas = ConectorCamasFalso(guion=[_intento(EstadoIntentoCamas.HTTP_503, codigo_http=503)])
    resultado = _ejecutar(camas, reintentos_max=0)
    assert resultado.exito is False
    assert len(camas.llamadas) == 1


def test_should_not_call_bed_system_inside_write_transaction() -> None:
    repo = RepositorioEnMemoria()
    inner = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.OK, box="BOX-1", codigo_http=200)]
    )

    class _Spy:
        def __init__(self) -> None:
            self.called_in_tx: list[bool] = []

        def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
            self.called_in_tx.append(repo.en_transaccion)
            return inner.asignar_box(paciente_id, clave)

        def consultar_estado(self) -> list[Any]:
            return inner.consultar_estado()

    spy = _Spy()
    _ejecutar(inner, repo=repo, conector=spy)
    assert spy.called_in_tx
    assert all(flag is False for flag in spy.called_in_tx)


def test_should_leave_episode_unchanged_when_bed_system_returns_box() -> None:
    repo = RepositorioEnMemoria()
    original = _episodio()
    repo.guardar_episodio(original)
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.OK, box="BOX-9", codigo_http=200)]
    )
    resultado = _ejecutar(camas, repo=repo)
    assert resultado.exito is True
    assert resultado.box == "BOX-9"
    assert repo.obtener_episodio(PACIENTE) == original
    asignacion = repo.obtener_asignacion_box(CLAVE)
    assert asignacion is not None
    assert asignacion.box is None
    assert original.estado_box is EstadoBox.SIN_ASIGNAR


def test_should_continue_attempt_numbers_when_command_runs_again_on_same_clave() -> None:
    repo = RepositorioEnMemoria()
    primero = ConectorCamasFalso(guion=[_intento(EstadoIntentoCamas.TIMEOUT)] * 3)
    _ejecutar(primero, repo=repo)
    segundo = ConectorCamasFalso(
        guion=[
            _intento(EstadoIntentoCamas.TIMEOUT),
            _intento(EstadoIntentoCamas.OK, box="BOX-2", codigo_http=200),
        ]
    )
    _ejecutar(segundo, repo=repo)
    assert [i.numero_intento for i in repo.listar_intentos_asignacion(CLAVE)] == [
        1,
        2,
        3,
        4,
        5,
    ]
    padre = repo.obtener_asignacion_box(CLAVE)
    assert padre is not None
    assert padre.total_intentos == 5


def test_should_raise_conflicto_episodio_when_second_clave_used_for_same_episode() -> None:
    repo = RepositorioEnMemoria()
    _ejecutar(
        ConectorCamasFalso(guion=[_intento(EstadoIntentoCamas.OK, box="BOX-1", codigo_http=200)]),
        repo=repo,
    )
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.OK, box="BOX-2", codigo_http=200)]
    )
    with pytest.raises(ErrorAsignacionCamas) as exc_info:
        ejecutar_llamadas_asignacion_resiliente(
            repo,
            camas,
            RelojFijo(RELOJ_INICIAL),
            PACIENTE,
            EPISODIO,
            "box:PAC-201:EV-OTHER",
        )
    assert exc_info.value.codigo == "conflicto_episodio"
    assert camas.llamadas == []


def test_should_reject_command_when_write_transaction_already_open() -> None:
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(_episodio())
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.OK, box="BOX-1", codigo_http=200)]
    )

    def _dentro_tx(tx: RepositorioEnMemoria) -> None:
        ejecutar_llamadas_asignacion_resiliente(
            tx, camas, RelojFijo(RELOJ_INICIAL), PACIENTE, EPISODIO, CLAVE
        )

    with pytest.raises(ErrorAsignacionCamas) as exc_info:
        repo.ejecutar_en_transaccion(_dentro_tx)
    assert exc_info.value.codigo == "transaccion_abierta"
    assert camas.llamadas == []


def test_should_not_retry_http_when_attempt_persist_fails() -> None:
    class _RepoFragil(RepositorioEnMemoria):
        def __init__(self) -> None:
            super().__init__()
            self._persistidos = 0

        def registrar_intento_asignacion(self, intento: Any) -> None:
            self._persistidos += 1
            if self._persistidos >= 2:
                raise RuntimeError("simulated persist failure")
            super().registrar_intento_asignacion(intento)

    repo = _RepoFragil()
    camas = ConectorCamasFalso(guion=[_intento(EstadoIntentoCamas.TIMEOUT)] * 3)
    with pytest.raises(RuntimeError, match="simulated persist failure"):
        _ejecutar(camas, repo=repo)
    assert len(camas.llamadas) == 2
    assert [i.numero_intento for i in repo.listar_intentos_asignacion(CLAVE)] == [1]


def test_should_raise_conflicto_clave_when_clave_reused_for_different_patient() -> None:
    repo = RepositorioEnMemoria()
    _ejecutar(
        ConectorCamasFalso(guion=[_intento(EstadoIntentoCamas.OK, box="BOX-1", codigo_http=200)]),
        repo=repo,
    )
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.OK, box="BOX-9", codigo_http=200)]
    )
    with pytest.raises(ErrorAsignacionCamas) as exc_info:
        ejecutar_llamadas_asignacion_resiliente(
            repo,
            camas,
            RelojFijo(RELOJ_INICIAL),
            "PAC-999",
            EPISODIO,
            CLAVE,
        )
    assert exc_info.value.codigo == "conflicto_clave"
    assert camas.llamadas == []
    padre = repo.obtener_asignacion_box(CLAVE)
    assert padre is not None
    assert padre.paciente_id == PACIENTE


def test_should_raise_conflicto_clave_when_clave_reused_for_different_episode() -> None:
    repo = RepositorioEnMemoria()
    _ejecutar(
        ConectorCamasFalso(guion=[_intento(EstadoIntentoCamas.OK, box="BOX-1", codigo_http=200)]),
        repo=repo,
    )
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.OK, box="BOX-9", codigo_http=200)]
    )
    with pytest.raises(ErrorAsignacionCamas) as exc_info:
        ejecutar_llamadas_asignacion_resiliente(
            repo,
            camas,
            RelojFijo(RELOJ_INICIAL),
            PACIENTE,
            99,
            CLAVE,
        )
    assert exc_info.value.codigo == "conflicto_clave"
    assert camas.llamadas == []


def test_should_reject_negative_reintentos_max() -> None:
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(_episodio())
    camas = ConectorCamasFalso(
        guion=[_intento(EstadoIntentoCamas.OK, box="BOX-1", codigo_http=200)]
    )
    with pytest.raises(ValueError, match="reintentos_max"):
        ejecutar_llamadas_asignacion_resiliente(
            repo,
            camas,
            RelojFijo(RELOJ_INICIAL),
            PACIENTE,
            EPISODIO,
            CLAVE,
            reintentos_max=-1,
        )
    assert camas.llamadas == []
