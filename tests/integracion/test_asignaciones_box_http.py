"""HTTP tests for POST /asignaciones-box (HU-05-02)."""

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.dobles import ConectorCamasFalso, RelojFijo
from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig
from urgencia.dominio.modelos import EpisodioPaciente, EstadoEpisodio
from urgencia.dominio.puertos import EstadoIntentoCamas, ResultadoAsignacionCamas
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

AHORA = datetime(2026, 12, 16, 11, 5, 30)


def _client(
    tmp_path: Path, camas: object | None = None
) -> tuple[TestClient, Path, ConectorCamasFalso | object]:
    db_path = tmp_path / "asignaciones.db"
    app = create_app(
        UrgenciaConfig(_env_file=None, URGENCIA_BD=db_path),
        reloj=RelojFijo(AHORA),
    )
    conector = camas if camas is not None else ConectorCamasFalso()
    app.state.conector = conector
    return TestClient(app), db_path, conector


def _en_cola(repo: RepositorioSQLite, paciente_id: str, categoria: int, event_id: str) -> None:
    triage = datetime(2026, 12, 16, 10, 0)
    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id=paciente_id,
            episodio=1,
            estado=EstadoEpisodio.EN_COLA,
            llegada_en=datetime(2026, 12, 16, 9, 50),
            ultimo_evento_en=triage,
            categoria=categoria,
            triage_en=triage,
            triage_event_id=event_id,
        )
    )


def _conteo(db_path: Path, tabla: str) -> int:
    with sqlite3.connect(db_path) as conn:
        return int(conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0])


def _conteos(db_path: Path) -> dict[str, int]:
    tablas = (
        "paciente",
        "asignacion_box",
        "intento_asignacion",
        "alerta",
        "cambio_estado",
    )
    return {tabla: _conteo(db_path, tabla) for tabla in tablas}


def test_should_assign_box_and_repeat_without_second_bed_call(tmp_path: Path) -> None:
    """First command is 201; the repeat is 200 and does not call the bed system again."""
    camas = ConectorCamasFalso(
        guion=[
            ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.OK,
                paciente_id="PAC-201",
                clave="box:PAC-201:EV-0005",
                box="BOX-3",
                codigo_http=200,
                latencia_ms=2,
            )
        ]
    )
    client, db_path, _ = _client(tmp_path, camas)
    _en_cola(RepositorioSQLite(db_path), "PAC-201", 3, "EV-0005")

    creado = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
    repetido = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})

    assert creado.status_code == 201
    assert creado.json()["estado"] == "asignado"
    assert creado.json()["box"] == "BOX-3"
    assert repetido.status_code == 200
    assert repetido.json()["estado"] == "asignado"
    assert repetido.json()["box"] == "BOX-3"
    assert len(camas.llamadas) == 1


def test_should_return_pending_after_timeouts(tmp_path: Path) -> None:
    """Three timeouts return 200 pendiente_de_box and cumulative intentos."""
    clave = "box:PAC-201:EV-0005"
    camas = ConectorCamasFalso(
        guion=[
            ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.TIMEOUT,
                paciente_id="PAC-201",
                clave=clave,
                latencia_ms=2,
            )
            for _ in range(3)
        ]
    )
    client, db_path, _ = _client(tmp_path, camas)
    _en_cola(RepositorioSQLite(db_path), "PAC-201", 3, "EV-0005")

    resp = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["estado"] == "pendiente_de_box"
    assert body["box"] is None
    assert body["intentos"] == 3
    assert body["ultimo_error"] == "timeout"
    assert body["clave"] == clave


def test_should_select_one_episode_when_body_is_omitted(tmp_path: Path) -> None:
    """A missing body assigns only the higher-priority waiting episode."""
    client, db_path, camas = _client(tmp_path)
    repo = RepositorioSQLite(db_path)
    _en_cola(repo, "PAC-HIGH", 2, "EV-H")
    _en_cola(repo, "PAC-LOW", 5, "EV-L")

    resp = client.post("/asignaciones-box")

    assert resp.status_code == 201
    assert resp.json()["paciente_id"] == "PAC-HIGH"
    assert len(camas.llamadas) == 1  # type: ignore[attr-defined]
    assert _conteo(db_path, "asignacion_box") == 1


def test_should_reject_unusable_targets_and_invalid_bodies(tmp_path: Path) -> None:
    """Unknown, not waiting, empty queue, blank id, fresh lock, and non-object bodies."""
    client, db_path, camas = _client(tmp_path)
    repo = RepositorioSQLite(db_path)
    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id="PAC-REG",
            episodio=1,
            estado=EstadoEpisodio.REGISTRADO,
            llegada_en=datetime(2026, 12, 16, 10, 0),
            ultimo_evento_en=datetime(2026, 12, 16, 10, 0),
        )
    )

    vacio = client.post("/asignaciones-box", json={})
    desconocido = client.post("/asignaciones-box", json={"paciente_id": "NOBODY"})
    fuera = client.post("/asignaciones-box", json={"paciente_id": "PAC-REG"})
    blanco = client.post("/asignaciones-box", json={"paciente_id": "  "})
    no_objeto = client.post(
        "/asignaciones-box",
        content=b"[]",
        headers={"content-type": "application/json"},
    )

    assert vacio.status_code == 409
    assert vacio.json()["error"]["codigo"] == "sin_elegible"
    assert desconocido.status_code == 409
    assert desconocido.json()["error"]["codigo"] == "paciente_desconocido"
    assert fuera.status_code == 409
    assert fuera.json()["error"]["codigo"] == "paciente_no_en_cola"
    assert blanco.status_code == 422
    assert blanco.json()["error"]["codigo"] == "payload_invalido"
    assert no_objeto.status_code == 400
    assert no_objeto.json()["error"]["codigo"] == "payload_invalido"
    assert camas.llamadas == []  # type: ignore[attr-defined]

    _en_cola(repo, "PAC-LOCK", 3, "EV-LOCK")
    repo.asegurar_asignacion_box("box:PAC-LOCK:EV-LOCK", "PAC-LOCK", 1, AHORA)
    en_curso = client.post("/asignaciones-box", json={"paciente_id": "PAC-LOCK"})
    assert en_curso.status_code == 422
    assert en_curso.json()["error"]["codigo"] == "asignacion_en_curso"


def test_should_annul_when_episode_leaves_queue_during_call(tmp_path: Path) -> None:
    """inicio_atencion during the bed call returns 409 and leaves the patient row."""
    db_path = tmp_path / "anula.db"

    class _Sale:
        def __init__(self) -> None:
            self.llamadas: list[tuple[str, str]] = []

        def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
            self.llamadas.append((paciente_id, clave))
            repo = RepositorioSQLite(db_path)
            actual = repo.obtener_episodio(paciente_id)
            assert actual is not None
            from dataclasses import replace

            repo.guardar_episodio(replace(actual, estado=EstadoEpisodio.EN_ATENCION))
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.OK,
                paciente_id=paciente_id,
                clave=clave,
                box="BOX-8",
                codigo_http=200,
                latencia_ms=1,
            )

        def consultar_estado(self) -> list[object]:
            return []

    client, _, _ = _client(tmp_path, _Sale())
    # _client created its own db path; rebuild so the connector and app share db_path.
    app = create_app(
        UrgenciaConfig(_env_file=None, URGENCIA_BD=db_path),
        reloj=RelojFijo(AHORA),
    )
    camas = _Sale()
    app.state.conector = camas
    client = TestClient(app)
    _en_cola(RepositorioSQLite(db_path), "PAC-201", 3, "EV-0005")

    resp = client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})

    assert resp.status_code == 409
    assert resp.json()["error"]["codigo"] == "episodio_ya_no_en_cola"
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT estado, estado_box FROM paciente WHERE paciente_id = 'PAC-201'"
        ).fetchone()
    assert row == ("EN_ATENCION", "SIN_ASIGNAR")


def test_should_not_assign_from_queue_query_or_event_ingestion(tmp_path: Path) -> None:
    """GET /cola and POST /eventos do not create assignment rows."""
    client, db_path, camas = _client(tmp_path)
    llegada = client.post(
        "/eventos",
        json={
            "event_id": "EV-L",
            "paciente_id": "PAC-1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T10:00",
        },
    )
    triage = client.post(
        "/eventos",
        json={
            "event_id": "EV-T",
            "paciente_id": "PAC-1",
            "tipo": "triage",
            "fecha_hora": "2026-12-16T10:05",
            "categoria": 3,
        },
    )
    assert llegada.status_code == 201
    assert triage.status_code == 201
    antes = _conteos(db_path)
    cola = client.get("/cola")

    assert cola.status_code == 200
    assert _conteos(db_path) == antes
    assert _conteo(db_path, "asignacion_box") == 0
    assert camas.llamadas == []  # type: ignore[attr-defined]


def test_should_serve_salud_while_assignment_waits_on_beds(tmp_path: Path) -> None:
    """A slow bed call must not freeze GET /salud on the event loop."""
    en_llamada = threading.Event()
    continuar = threading.Event()
    client, db_path, _ = _client(tmp_path, _ConectorLento(en_llamada, continuar))
    _en_cola(RepositorioSQLite(db_path), "PAC-201", 3, "EV-0005")

    with ThreadPoolExecutor(max_workers=1) as pool:
        pendiente = pool.submit(
            lambda: client.post("/asignaciones-box", json={"paciente_id": "PAC-201"})
        )
        assert en_llamada.wait(timeout=5)
        salud = client.get("/salud")
        continuar.set()
        asignacion = pendiente.result(timeout=5)

    assert salud.status_code == 200
    assert asignacion.status_code == 201


class _ConectorLento:
    """Hold the bed call until the health check has been requested."""

    def __init__(self, en_llamada: threading.Event, continuar: threading.Event) -> None:
        self._en_llamada = en_llamada
        self._continuar = continuar
        self.llamadas: list[tuple[str, str]] = []

    def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
        self.llamadas.append((paciente_id, clave))
        self._en_llamada.set()
        assert self._continuar.wait(timeout=5)
        return ResultadoAsignacionCamas(
            estado=EstadoIntentoCamas.OK,
            paciente_id=paciente_id,
            clave=clave,
            box="BOX-1",
            codigo_http=200,
            latencia_ms=1,
        )

    def consultar_estado(self) -> list[object]:
        return []


def test_should_return_box_ocupado_without_occupant_in_the_body(tmp_path: Path) -> None:
    """An occupied label is HTTP 200 and the occupant is only on the alert."""
    clave = "box:PAC-B:EV-B"
    camas = ConectorCamasFalso(
        guion=[
            ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.OK,
                paciente_id="PAC-B",
                clave=clave,
                box="BOX-1",
                codigo_http=200,
                latencia_ms=2,
            )
        ]
    )
    client, db_path, _ = _client(tmp_path, camas)
    repo = RepositorioSQLite(db_path)
    _en_cola(repo, "PAC-A", 2, "EV-A")
    _en_cola(repo, "PAC-B", 3, "EV-B")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            UPDATE paciente
            SET estado_box = 'BOX_ASIGNADO', box = 'BOX-1'
            WHERE paciente_id = 'PAC-A'
            """
        )
        conn.execute(
            """
            INSERT INTO asignacion_box (
                clave, paciente_id, episodio, estado, box, total_intentos
            ) VALUES ('box:PAC-A:EV-A', 'PAC-A', 1, 'BOX_ASIGNADO', 'BOX-1', 1)
            """
        )
        conn.commit()

    resp = client.post("/asignaciones-box", json={"paciente_id": "PAC-B"})
    alertas = client.get("/alertas", params={"tipo": "inconsistencia_camas"})

    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["estado"] == "pendiente_de_box"
    assert cuerpo["box"] is None
    assert cuerpo["ultimo_error"] == "box_ocupado"
    assert "paciente_id_ocupante" not in cuerpo
    assert "episodio_ocupante" not in cuerpo
    datos = alertas.json()["alertas"][0]["datos"]
    assert datos["paciente_id_ocupante"] == "PAC-A"
    assert datos["episodio_ocupante"] == 1
