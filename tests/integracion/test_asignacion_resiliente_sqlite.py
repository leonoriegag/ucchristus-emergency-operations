"""SQLite integration tests for resilient assignment attempt persistence."""

import sqlite3
from datetime import datetime
from pathlib import Path

from tests.dobles import ConectorCamasFalso, RelojFijo
from urgencia.aplicacion.asignacion_camas import (
    ErrorAsignacionCamas,
    ejecutar_llamadas_asignacion_resiliente,
)
from urgencia.dominio.modelos import EpisodioPaciente, EstadoEpisodio
from urgencia.dominio.puertos import (
    ConflictoIntegridadError,
    EstadoIntentoCamas,
    IntentoAsignacionRegistro,
    ResultadoAsignacionCamas,
)
from urgencia.infraestructura.persistencia.bd import abrir_conexion, aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

PACIENTE = "PAC-201"
CLAVE = "box:PAC-201:EV-1"
RELOJ = datetime(2026, 12, 16, 11, 5)


def _repo(tmp_path: Path) -> tuple[Path, RepositorioSQLite]:
    db_path = tmp_path / "urgencia_asignacion.db"
    aplicar_migraciones(db_path)
    return db_path, RepositorioSQLite(db_path)


def _insertar_paciente(repo: RepositorioSQLite) -> None:
    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id=PACIENTE,
            episodio=1,
            estado=EstadoEpisodio.EN_COLA,
            llegada_en=datetime(2026, 12, 16, 10, 0),
            ultimo_evento_en=datetime(2026, 12, 16, 10, 5),
            categoria=3,
            triage_en=datetime(2026, 12, 16, 10, 5),
            triage_event_id="EV-1",
        )
    )


def _ok() -> ResultadoAsignacionCamas:
    return ResultadoAsignacionCamas(
        estado=EstadoIntentoCamas.OK,
        paciente_id=PACIENTE,
        clave=CLAVE,
        box="BOX-3",
        codigo_http=200,
        latencia_ms=8,
    )


def test_should_persist_contiguous_attempts_and_parent_en_curso_without_box(
    tmp_path: Path,
) -> None:
    db_path, repo = _repo(tmp_path)
    _insertar_paciente(repo)
    camas = ConectorCamasFalso(
        guion=[
            ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.TIMEOUT,
                paciente_id=PACIENTE,
                clave=CLAVE,
                latencia_ms=3,
            ),
            ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.HTTP_503,
                paciente_id=PACIENTE,
                clave=CLAVE,
                codigo_http=503,
                latencia_ms=4,
            ),
            _ok(),
        ]
    )

    resultado = ejecutar_llamadas_asignacion_resiliente(
        repo, camas, RelojFijo(RELOJ), PACIENTE, 1, CLAVE, reintentos_max=2
    )

    assert resultado.exito is True
    intentos = repo.listar_intentos_asignacion(CLAVE)
    assert [i.numero_intento for i in intentos] == [1, 2, 3]
    assert [i.resultado for i in intentos] == [
        EstadoIntentoCamas.TIMEOUT,
        EstadoIntentoCamas.HTTP_503,
        EstadoIntentoCamas.OK,
    ]
    padre = repo.obtener_asignacion_box(CLAVE)
    assert padre is not None
    assert padre.estado == "EN_CURSO"
    assert padre.box is None
    assert padre.total_intentos == 3

    with abrir_conexion(db_path) as conn:
        fk = conn.execute(
            "SELECT clave FROM intento_asignacion WHERE clave = ?",
            (CLAVE,),
        ).fetchall()
        assert len(fk) == 3
        ep = repo.obtener_episodio(PACIENTE)
        assert ep is not None
        assert ep.box is None


def test_should_raise_paciente_desconocido_without_leaking_sqlite_when_patient_missing(
    tmp_path: Path,
) -> None:
    _, repo = _repo(tmp_path)
    camas = ConectorCamasFalso(guion=[_ok()])

    try:
        ejecutar_llamadas_asignacion_resiliente(
            repo, camas, RelojFijo(RELOJ), PACIENTE, 1, CLAVE
        )
        raise AssertionError("Expected ErrorAsignacionCamas")
    except ErrorAsignacionCamas as exc:
        assert exc.codigo == "paciente_desconocido"
        assert not isinstance(exc, sqlite3.Error)
        assert type(exc).__name__ == "ErrorAsignacionCamas"


def test_should_set_ultimo_error_when_retries_exhausted(tmp_path: Path) -> None:
    _, repo = _repo(tmp_path)
    _insertar_paciente(repo)
    camas = ConectorCamasFalso(
        guion=[
            ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.HTTP_5XX,
                paciente_id=PACIENTE,
                clave=CLAVE,
                codigo_http=500,
                latencia_ms=2,
            )
        ]
        * 3
    )
    resultado = ejecutar_llamadas_asignacion_resiliente(
        repo, camas, RelojFijo(RELOJ), PACIENTE, 1, CLAVE, reintentos_max=2
    )
    assert resultado.exito is False
    padre = repo.obtener_asignacion_box(CLAVE)
    assert padre is not None
    assert padre.ultimo_error == "http_5xx"
    assert padre.total_intentos == 3


def test_should_append_attempt_numbers_across_commands_on_same_clave(tmp_path: Path) -> None:
    _, repo = _repo(tmp_path)
    _insertar_paciente(repo)
    ejecutar_llamadas_asignacion_resiliente(
        repo,
        ConectorCamasFalso(
            guion=[
                ResultadoAsignacionCamas(
                    estado=EstadoIntentoCamas.TIMEOUT,
                    paciente_id=PACIENTE,
                    clave=CLAVE,
                    latencia_ms=1,
                )
            ]
            * 3
        ),
        RelojFijo(RELOJ),
        PACIENTE,
        1,
        CLAVE,
        reintentos_max=2,
    )
    ejecutar_llamadas_asignacion_resiliente(
        repo,
        ConectorCamasFalso(
            guion=[
                ResultadoAsignacionCamas(
                    estado=EstadoIntentoCamas.TIMEOUT,
                    paciente_id=PACIENTE,
                    clave=CLAVE,
                    latencia_ms=1,
                ),
                _ok(),
            ]
        ),
        RelojFijo(RELOJ),
        PACIENTE,
        1,
        CLAVE,
        reintentos_max=2,
    )
    intentos = repo.listar_intentos_asignacion(CLAVE)
    assert [i.numero_intento for i in intentos] == [1, 2, 3, 4, 5]
    padre = repo.obtener_asignacion_box(CLAVE)
    assert padre is not None
    assert padre.total_intentos == 5


def test_should_raise_conflicto_episodio_when_second_clave_for_same_episode(
    tmp_path: Path,
) -> None:
    _, repo = _repo(tmp_path)
    _insertar_paciente(repo)
    ejecutar_llamadas_asignacion_resiliente(
        repo, ConectorCamasFalso(guion=[_ok()]), RelojFijo(RELOJ), PACIENTE, 1, CLAVE
    )
    camas = ConectorCamasFalso(guion=[_ok()])
    try:
        ejecutar_llamadas_asignacion_resiliente(
            repo,
            camas,
            RelojFijo(RELOJ),
            PACIENTE,
            1,
            "box:PAC-201:EV-OTHER",
        )
        raise AssertionError("Expected ErrorAsignacionCamas")
    except ErrorAsignacionCamas as exc:
        assert exc.codigo == "conflicto_episodio"
        assert not isinstance(exc, sqlite3.Error)
    assert camas.llamadas == []
    padre = repo.obtener_asignacion_box(CLAVE)
    assert padre is not None
    assert padre.clave == CLAVE


def test_should_not_call_beds_when_patient_is_missing(tmp_path: Path) -> None:
    _, repo = _repo(tmp_path)
    camas = ConectorCamasFalso(guion=[_ok()])
    try:
        ejecutar_llamadas_asignacion_resiliente(
            repo, camas, RelojFijo(RELOJ), PACIENTE, 1, CLAVE
        )
        raise AssertionError("Expected ErrorAsignacionCamas")
    except ErrorAsignacionCamas as exc:
        assert exc.codigo == "paciente_desconocido"
    assert camas.llamadas == []


def test_should_raise_conflicto_clave_when_clave_reused_for_different_patient(
    tmp_path: Path,
) -> None:
    _, repo = _repo(tmp_path)
    _insertar_paciente(repo)
    ejecutar_llamadas_asignacion_resiliente(
        repo, ConectorCamasFalso(guion=[_ok()]), RelojFijo(RELOJ), PACIENTE, 1, CLAVE
    )
    camas = ConectorCamasFalso(guion=[_ok()])
    try:
        ejecutar_llamadas_asignacion_resiliente(
            repo, camas, RelojFijo(RELOJ), "PAC-999", 1, CLAVE
        )
        raise AssertionError("Expected ErrorAsignacionCamas")
    except ErrorAsignacionCamas as exc:
        assert exc.codigo == "conflicto_clave"
    assert camas.llamadas == []
    padre = repo.obtener_asignacion_box(CLAVE)
    assert padre is not None
    assert padre.paciente_id == PACIENTE


def test_should_not_map_missing_assignment_parent_as_paciente_desconocido(
    tmp_path: Path,
) -> None:
    _, repo = _repo(tmp_path)
    try:
        repo.registrar_intento_asignacion(
            IntentoAsignacionRegistro(
                clave="box:missing:EV-1",
                numero_intento=1,
                resultado=EstadoIntentoCamas.OK,
                codigo_http=200,
                latencia_ms=1,
                box="BOX-1",
                creado_en=RELOJ,
            )
        )
        raise AssertionError("Expected ConflictoIntegridadError")
    except ConflictoIntegridadError as exc:
        assert exc.codigo != "paciente_desconocido"
        assert not isinstance(exc, sqlite3.Error)


def test_should_reject_nested_write_transaction_on_sqlite(tmp_path: Path) -> None:
    _, repo = _repo(tmp_path)
    _insertar_paciente(repo)
    camas = ConectorCamasFalso(guion=[_ok()])

    def _dentro_tx(tx: RepositorioSQLite) -> None:
        ejecutar_llamadas_asignacion_resiliente(
            tx, camas, RelojFijo(RELOJ), PACIENTE, 1, CLAVE
        )

    try:
        repo.ejecutar_en_transaccion(_dentro_tx)
        raise AssertionError("Expected ErrorAsignacionCamas")
    except ErrorAsignacionCamas as exc:
        assert exc.codigo == "transaccion_abierta"
    assert camas.llamadas == []
