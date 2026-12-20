"""SQLite integration tests for box-assignment reserve and close (HU-05-02)."""

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.dobles import ConectorCamasFalso, RelojFijo
from urgencia.aplicacion.asignar_box import ErrorAsignarBox, asignar_box
from urgencia.aplicacion.procesar_evento import procesar_evento_dict
from urgencia.dominio.modelos import (
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    ResultadoRecepcion,
    TiemposObjetivo,
)
from urgencia.dominio.puertos import (
    EstadoIntentoCamas,
    IntentoAsignacionRegistro,
    ResultadoAsignacionCamas,
)
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones, obtener_version_esquema
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

AHORA = datetime(2026, 12, 16, 11, 5, 30)
OBJETIVOS = TiemposObjetivo()


def _repo(tmp_path: Path) -> tuple[Path, RepositorioSQLite, int]:
    db_path = tmp_path / "asignar_box.db"
    aplicar_migraciones(db_path)
    return db_path, RepositorioSQLite(db_path), obtener_version_esquema(db_path)


def _episodio(
    paciente_id: str = "PAC-201",
    triage_event_id: str = "EV-0005",
) -> EpisodioPaciente:
    return EpisodioPaciente(
        paciente_id=paciente_id,
        episodio=1,
        estado=EstadoEpisodio.EN_COLA,
        llegada_en=datetime(2026, 12, 16, 10, 0),
        ultimo_evento_en=datetime(2026, 12, 16, 10, 5),
        categoria=3,
        triage_en=datetime(2026, 12, 16, 10, 5),
        triage_event_id=triage_event_id,
    )


def _ok(paciente_id: str, clave: str, box: str = "BOX-3") -> ResultadoAsignacionCamas:
    return ResultadoAsignacionCamas(
        estado=EstadoIntentoCamas.OK,
        paciente_id=paciente_id,
        clave=clave,
        box=box,
        codigo_http=200,
        latencia_ms=4,
    )


def _timeout(paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
    return ResultadoAsignacionCamas(
        estado=EstadoIntentoCamas.TIMEOUT,
        paciente_id=paciente_id,
        clave=clave,
        latencia_ms=4,
    )


def test_should_refresh_en_curso_desde_without_resetting_attempts(tmp_path: Path) -> None:
    """Reclaim keeps total_intentos and moves en_curso_desde."""
    _db_path, repo, version = _repo(tmp_path)
    repo.guardar_episodio(_episodio())
    clave = "box:PAC-201:EV-0005"
    repo.asegurar_asignacion_box(clave, "PAC-201", 1, AHORA - timedelta(minutes=5))
    repo.registrar_intento_asignacion(
        IntentoAsignacionRegistro(
            clave=clave,
            numero_intento=1,
            resultado=EstadoIntentoCamas.TIMEOUT,
            codigo_http=None,
            latencia_ms=10,
            box=None,
            creado_en=AHORA - timedelta(minutes=5),
        )
    )
    antes = repo.obtener_asignacion_box(clave)
    assert antes is not None
    assert antes.total_intentos == 1

    reclamada = repo.reclamar_asignacion_box(clave, "PAC-201", 1, AHORA)

    assert reclamada.total_intentos == 1
    assert reclamada.ultimo_error == "timeout"
    assert reclamada.en_curso_desde == AHORA
    assert reclamada.box is None
    assert obtener_version_esquema(_db_path) == version


def test_should_close_box_state_audit_and_alert_together(tmp_path: Path) -> None:
    """A successful command writes patient box state, audit, and no pending alert."""
    db_path, repo, version = _repo(tmp_path)
    repo.guardar_episodio(_episodio())
    camas = ConectorCamasFalso(guion=[_ok("PAC-201", "box:PAC-201:EV-0005", "BOX-3")])

    resultado = asignar_box(
        repo,
        camas,
        RelojFijo(AHORA),
        OBJETIVOS,
        paciente_id="PAC-201",
    )

    assert resultado.estado == "asignado"
    assert resultado.box == "BOX-3"
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        paciente = conn.execute(
            "SELECT estado, estado_box, box FROM paciente WHERE paciente_id = 'PAC-201'"
        ).fetchone()
        cambios = conn.execute(
            "SELECT tipo, desde, hasta, causa_tipo, causa_id FROM cambio_estado"
        ).fetchall()
        alertas = conn.execute("SELECT COUNT(*) FROM alerta").fetchone()[0]
    assert paciente["estado"] == "EN_COLA"
    assert paciente["estado_box"] == "BOX_ASIGNADO"
    assert paciente["box"] == "BOX-3"
    assert len(cambios) == 1
    assert cambios[0]["tipo"] == "box"
    assert cambios[0]["causa_tipo"] == "comando"
    assert cambios[0]["causa_id"] == "box:PAC-201:EV-0005"
    assert alertas == 0
    assert obtener_version_esquema(db_path) == version


def test_should_keep_attempts_when_close_transaction_fails(tmp_path: Path) -> None:
    """Attempt rows committed before close survive a close rollback."""
    db_path, repo, _version = _repo(tmp_path)
    repo.guardar_episodio(_episodio())

    class _FallaAlCerrar(RepositorioSQLite):
        def guardar_episodio(self, episodio: EpisodioPaciente, cambio=None) -> None:  # type: ignore[no-untyped-def]
            if episodio.estado_box is EstadoBox.BOX_ASIGNADO:
                raise RuntimeError("close failed")
            super().guardar_episodio(episodio, cambio)

    falla = _FallaAlCerrar(db_path)
    camas = ConectorCamasFalso(guion=[_ok("PAC-201", "box:PAC-201:EV-0005")])

    with pytest.raises(RuntimeError, match="close failed"):
        asignar_box(falla, camas, RelojFijo(AHORA), OBJETIVOS, paciente_id="PAC-201")

    with sqlite3.connect(db_path) as conn:
        intentos = conn.execute("SELECT COUNT(*) FROM intento_asignacion").fetchone()[0]
        estado_box = conn.execute(
            "SELECT estado_box FROM paciente WHERE paciente_id = 'PAC-201'"
        ).fetchone()[0]
    assert intentos == 1
    assert estado_box == "SIN_ASIGNAR"


def test_should_keep_episode_in_queue_when_box_stays_pending(tmp_path: Path) -> None:
    """Exhausted retries set PENDIENTE_DE_BOX and leave estado EN_COLA."""
    db_path, repo, _version = _repo(tmp_path)
    repo.guardar_episodio(_episodio())
    clave = "box:PAC-201:EV-0005"
    camas = ConectorCamasFalso(guion=[_timeout("PAC-201", clave) for _ in range(3)])

    resultado = asignar_box(
        repo, camas, RelojFijo(AHORA), OBJETIVOS, paciente_id="PAC-201"
    )

    assert resultado.estado == "pendiente_de_box"
    assert resultado.intentos == 3
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT estado, estado_box FROM paciente WHERE paciente_id = 'PAC-201'"
        ).fetchone()
        alertas = conn.execute(
            "SELECT clave_dedup FROM alerta WHERE tipo = 'pendiente_de_box'"
        ).fetchall()
    assert row == ("EN_COLA", "PENDIENTE_DE_BOX")
    assert alertas == [("pendiente_de_box:PAC-201:1",)]


def test_should_reject_clave_owned_by_another_episode_without_bed_call(tmp_path: Path) -> None:
    """Reusing a clave for a different patient is conflicto_clave and skips HTTP."""
    db_path, repo, _version = _repo(tmp_path)
    repo.guardar_episodio(_episodio("PAC-201", "EV-0005"))
    repo.guardar_episodio(_episodio("PAC-OTHER", "EV-9"))
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO asignacion_box (
                clave, paciente_id, episodio, estado, box,
                total_intentos, ultimo_error, en_curso_desde
            ) VALUES (
                'box:PAC-201:EV-0005', 'PAC-OTHER', 1, 'PENDIENTE_DE_BOX',
                NULL, 1, 'timeout', ?
            )
            """,
            ((AHORA - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S"),),
        )
        conn.commit()
    camas = ConectorCamasFalso()

    with pytest.raises(ErrorAsignarBox) as exc:
        asignar_box(
            repo, camas, RelojFijo(AHORA), OBJETIVOS, paciente_id="PAC-201"
        )

    assert exc.value.codigo == "conflicto_clave"
    assert camas.llamadas == []


def test_should_claim_different_episodes_when_automatic_commands_overlap(tmp_path: Path) -> None:
    """Two overlapping omitted-body commands claim two different claves."""
    db_path, repo, _version = _repo(tmp_path)
    repo.guardar_episodio(_episodio("PAC-A", "EV-A"))
    repo.guardar_episodio(_episodio("PAC-B", "EV-B"))
    listo = threading.Barrier(3)
    camas = _ConectorTrasBarrera(listo)

    def _asignar() -> str:
        resultado = asignar_box(RepositorioSQLite(db_path), camas, RelojFijo(AHORA), OBJETIVOS)
        assert resultado.paciente_id is not None
        return resultado.paciente_id

    with ThreadPoolExecutor(max_workers=2) as pool:
        primero = pool.submit(_asignar)
        segundo = pool.submit(_asignar)
        listo.wait(timeout=5)
        pacientes = {primero.result(timeout=5), segundo.result(timeout=5)}

    assert pacientes == {"PAC-A", "PAC-B"}
    with sqlite3.connect(db_path) as conn:
        claves = {
            row[0]
            for row in conn.execute("SELECT clave FROM asignacion_box").fetchall()
        }
    assert claves == {"box:PAC-A:EV-A", "box:PAC-B:EV-B"}


class _ConectorTrasBarrera:
    """Release both overlapping callers only after both have reserved."""

    def __init__(self, barrera: threading.Barrier) -> None:
        self._barrera = barrera
        self.llamadas: list[tuple[str, str]] = []
        self._lock = threading.Lock()
        self._siguiente = 1

    def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
        self._barrera.wait(timeout=5)
        with self._lock:
            self.llamadas.append((paciente_id, clave))
            box = f"BOX-{self._siguiente}"
            self._siguiente += 1
        return ResultadoAsignacionCamas(
            estado=EstadoIntentoCamas.OK,
            paciente_id=paciente_id,
            clave=clave,
            box=box,
            codigo_http=200,
            latencia_ms=1,
        )

    def consultar_estado(self) -> list[object]:
        return []


class _ConectorEtiquetaFija:
    """Return one label after both callers have reserved."""

    def __init__(self, barrera: threading.Barrier, box: str) -> None:
        self._barrera = barrera
        self._box = box

    def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
        self._barrera.wait(timeout=5)
        return ResultadoAsignacionCamas(
            estado=EstadoIntentoCamas.OK,
            paciente_id=paciente_id,
            clave=clave,
            box=self._box,
            codigo_http=200,
            latencia_ms=1,
        )

    def consultar_estado(self) -> list[object]:
        return []


def _aceptar(repo: RepositorioSQLite, evento: dict[str, object]) -> None:
    resultado = procesar_evento_dict(evento, repo, RelojFijo(AHORA))
    assert resultado.resultado is ResultadoRecepcion.ACEPTADO


def test_should_keep_one_active_holder_when_two_episodes_receive_same_label(
    tmp_path: Path,
) -> None:
    """Overlapping closes confirm one BOX-1 and leave the other box_ocupado."""
    db_path, repo, _version = _repo(tmp_path)
    repo.guardar_episodio(_episodio("PAC-A", "EV-A"))
    repo.guardar_episodio(_episodio("PAC-B", "EV-B"))
    listo = threading.Barrier(3)
    camas = _ConectorEtiquetaFija(listo, "BOX-1")

    def _asignar(paciente_id: str) -> str:
        resultado = asignar_box(
            RepositorioSQLite(db_path),
            camas,
            RelojFijo(AHORA),
            OBJETIVOS,
            paciente_id=paciente_id,
        )
        return f"{resultado.estado}:{resultado.ultimo_error}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        primero = pool.submit(_asignar, "PAC-A")
        segundo = pool.submit(_asignar, "PAC-B")
        listo.wait(timeout=5)
        estados = {primero.result(timeout=5), segundo.result(timeout=5)}

    assert estados == {"asignado:None", "pendiente_de_box:box_ocupado"}
    with sqlite3.connect(db_path) as conn:
        activos = conn.execute(
            "SELECT COUNT(*) FROM asignacion_box WHERE estado = 'BOX_ASIGNADO' AND box = 'BOX-1'"
        ).fetchone()
    assert activos is not None
    assert int(activos[0]) == 1


def test_should_leave_one_row_when_same_episode_is_claimed_concurrently(
    tmp_path: Path,
) -> None:
    """Two commands for one episode keep a single clave."""
    db_path, repo, _version = _repo(tmp_path)
    repo.guardar_episodio(_episodio("PAC-201", "EV-0005"))
    camas = ConectorCamasFalso()

    def _asignar() -> str:
        try:
            asignar_box(
                RepositorioSQLite(db_path),
                camas,
                RelojFijo(AHORA),
                OBJETIVOS,
                paciente_id="PAC-201",
            )
        except ErrorAsignarBox as exc:
            return exc.codigo
        return "ok"

    with ThreadPoolExecutor(max_workers=2) as pool:
        codigos = {pool.submit(_asignar).result(timeout=5) for _ in range(2)}

    assert "ok" in codigos
    with sqlite3.connect(db_path) as conn:
        claves = [row[0] for row in conn.execute("SELECT clave FROM asignacion_box")]
    assert claves == ["box:PAC-201:EV-0005"]


def test_should_reject_second_active_box_row(tmp_path: Path) -> None:
    """SQLite rejects a second BOX_ASIGNADO row for the same label."""
    db_path, repo, _version = _repo(tmp_path)
    repo.guardar_episodio(_episodio("PAC-A", "EV-A"))
    repo.guardar_episodio(_episodio("PAC-B", "EV-B"))
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO asignacion_box (
                clave, paciente_id, episodio, estado, box, total_intentos
            ) VALUES ('box:PAC-A:EV-A', 'PAC-A', 1, 'BOX_ASIGNADO', 'BOX-1', 1)
            """
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO asignacion_box (
                    clave, paciente_id, episodio, estado, box, total_intentos
                ) VALUES ('box:PAC-B:EV-B', 'PAC-B', 1, 'BOX_ASIGNADO', 'BOX-1', 1)
                """
            )


@pytest.mark.parametrize("tipo", ["alta", "hospitalizacion"])
def test_should_keep_assignment_row_when_episode_is_discharged(tmp_path: Path, tipo: str) -> None:
    """Clinical closure does not rewrite the active assignment row."""
    db_path, repo, _version = _repo(tmp_path)
    repo.guardar_episodio(_episodio("PAC-201", "EV-0005"))
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO asignacion_box (
                clave, paciente_id, episodio, estado, box, total_intentos
            ) VALUES ('box:PAC-201:EV-0005', 'PAC-201', 1, 'BOX_ASIGNADO', 'BOX-1', 1)
            """
        )
        conn.commit()
    _aceptar(
        repo,
        {
            "event_id": "EV-CIERRE",
            "paciente_id": "PAC-201",
            "tipo": tipo,
            "fecha_hora": "2026-12-16T11:00",
        },
    )
    with sqlite3.connect(db_path) as conn:
        fila = conn.execute(
            "SELECT estado, box, episodio FROM asignacion_box WHERE clave = 'box:PAC-201:EV-0005'"
        ).fetchone()
    assert fila == ("BOX_ASIGNADO", "BOX-1", 1)


def test_should_keep_old_label_occupied_after_reentry(tmp_path: Path) -> None:
    """A new episode does not inherit or free the previous active box."""
    _db_path, repo, _version = _repo(tmp_path)
    for evento in (
        {
            "event_id": "EV-L1",
            "paciente_id": "PAC-201",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T10:00",
        },
        {
            "event_id": "EV-T1",
            "paciente_id": "PAC-201",
            "tipo": "triage",
            "fecha_hora": "2026-12-16T10:05",
            "categoria": 3,
        },
    ):
        _aceptar(repo, evento)
    asignar_box(
        repo,
        ConectorCamasFalso(guion=[_ok("PAC-201", "box:PAC-201:EV-T1", "BOX-1")]),
        RelojFijo(AHORA),
        OBJETIVOS,
        paciente_id="PAC-201",
    )
    for evento in (
        {
            "event_id": "EV-ALTA",
            "paciente_id": "PAC-201",
            "tipo": "alta",
            "fecha_hora": "2026-12-16T11:00",
        },
        {
            "event_id": "EV-L2",
            "paciente_id": "PAC-201",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T12:00",
        },
        {
            "event_id": "EV-T2",
            "paciente_id": "PAC-201",
            "tipo": "triage",
            "fecha_hora": "2026-12-16T12:05",
            "categoria": 4,
        },
    ):
        _aceptar(repo, evento)

    ocupado = asignar_box(
        repo,
        ConectorCamasFalso(guion=[_ok("PAC-201", "box:PAC-201:EV-T2", "BOX-1")]),
        RelojFijo(datetime(2026, 12, 16, 12, 10)),
        OBJETIVOS,
        paciente_id="PAC-201",
    )
    assert ocupado.estado == "pendiente_de_box"
    assert ocupado.ultimo_error == "box_ocupado"
    assert ocupado.clave == "box:PAC-201:EV-T2"
    with sqlite3.connect(_db_path) as conn:
        anterior = conn.execute(
            """
            SELECT estado, box FROM asignacion_box
            WHERE paciente_id = 'PAC-201' AND episodio = 1
            """
        ).fetchone()
    assert anterior == ("BOX_ASIGNADO", "BOX-1")


def test_should_confirm_free_label_on_first_response_for_new_clave(tmp_path: Path) -> None:
    """The first response for a new clave may confirm a label episode 1 does not hold."""
    _db_path, repo, _version = _repo(tmp_path)
    for evento in (
        {
            "event_id": "EV-L1",
            "paciente_id": "PAC-201",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T10:00",
        },
        {
            "event_id": "EV-T1",
            "paciente_id": "PAC-201",
            "tipo": "triage",
            "fecha_hora": "2026-12-16T10:05",
            "categoria": 3,
        },
    ):
        _aceptar(repo, evento)
    asignar_box(
        repo,
        ConectorCamasFalso(guion=[_ok("PAC-201", "box:PAC-201:EV-T1", "BOX-1")]),
        RelojFijo(AHORA),
        OBJETIVOS,
        paciente_id="PAC-201",
    )
    for evento in (
        {
            "event_id": "EV-ALTA",
            "paciente_id": "PAC-201",
            "tipo": "alta",
            "fecha_hora": "2026-12-16T11:00",
        },
        {
            "event_id": "EV-L2",
            "paciente_id": "PAC-201",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T12:00",
        },
        {
            "event_id": "EV-T2",
            "paciente_id": "PAC-201",
            "tipo": "triage",
            "fecha_hora": "2026-12-16T12:05",
            "categoria": 4,
        },
    ):
        _aceptar(repo, evento)

    libre = asignar_box(
        repo,
        ConectorCamasFalso(guion=[_ok("PAC-201", "box:PAC-201:EV-T2", "BOX-2")]),
        RelojFijo(datetime(2026, 12, 16, 12, 10)),
        OBJETIVOS,
        paciente_id="PAC-201",
    )

    assert libre.estado == "asignado"
    assert libre.box == "BOX-2"
    assert libre.clave == "box:PAC-201:EV-T2"
    with sqlite3.connect(_db_path) as conn:
        anterior = conn.execute(
            """
            SELECT estado, box FROM asignacion_box
            WHERE paciente_id = 'PAC-201' AND episodio = 1
            """
        ).fetchone()
    assert anterior == ("BOX_ASIGNADO", "BOX-1")
