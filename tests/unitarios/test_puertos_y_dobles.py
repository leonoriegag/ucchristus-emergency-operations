"""Unit tests for domain ports, boundary isolation, and substitute adapters."""

import ast
from datetime import datetime
from pathlib import Path

from urgencia.dominio.puertos import (
    AsignacionExterna,
    ConectorCamas,
    EstadoIntentoCamas,
    Reloj,
    Repositorio,
    ResultadoAsignacionCamas,
)

FORBIDDEN_DOMAIN_IMPORTS = {"fastapi", "sqlite3", "httpx"}


def test_should_have_zero_forbidden_imports_and_wall_clock_calls_in_dominio() -> None:
    """Ensure every module under src/urgencia/dominio stays pure."""
    dominio_dir = Path(__file__).resolve().parents[2] / "src" / "urgencia" / "dominio"
    py_files = sorted(dominio_dir.rglob("*.py"))
    assert py_files, "Expected at least one module in src/urgencia/dominio"

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_pkg = alias.name.split(".")[0]
                    assert root_pkg not in FORBIDDEN_DOMAIN_IMPORTS, (
                        f"Forbidden import '{alias.name}' in {py_file.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                root_pkg = node.module.split(".")[0]
                assert root_pkg not in FORBIDDEN_DOMAIN_IMPORTS, (
                    f"Forbidden import '{node.module}' in {py_file.name}"
                )
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"now", "utcnow", "today"}
            ):
                if (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "datetime"
                ) or (
                    isinstance(node.func.value, ast.Attribute)
                    and node.func.value.attr == "datetime"
                ):
                    raise AssertionError(
                        f"Forbidden wall-clock call 'datetime.{node.func.attr}()' in {py_file.name}"
                    )


def test_should_expose_runtime_checkable_port_protocols_and_dtos() -> None:
    """Verify Repositorio, ConectorCamas, and Reloj protocols and port DTOs exist."""
    resultado = ResultadoAsignacionCamas(
        estado=EstadoIntentoCamas.OK,
        paciente_id="PAC-201",
        clave="box:PAC-201:EV-001",
        box="BOX-3",
        codigo_http=200,
        latencia_ms=12,
    )
    asignacion = AsignacionExterna(
        clave="box:PAC-201:EV-001",
        paciente_id="PAC-201",
        box="BOX-3",
    )

    assert resultado.estado == EstadoIntentoCamas.OK
    assert resultado.box == "BOX-3"
    assert asignacion.paciente_id == "PAC-201"
    assert isinstance(Repositorio, type)
    assert isinstance(ConectorCamas, type)
    assert isinstance(Reloj, type)


def test_should_satisfy_protocol_contracts_with_minimal_in_memory_stubs() -> None:
    """Confirm structural typing works without inheriting from domain classes."""

    class _DummyClock:
        def ahora(self) -> datetime:
            return datetime(2026, 12, 17, 11, 5)

    class _DummyRepo:
        @property
        def en_transaccion(self) -> bool:
            return False

        def ejecutar_en_transaccion(self, fn):  # type: ignore[no-untyped-def]
            return fn(self)

        def obtener_reloj_dominio(self) -> datetime | None:
            return None

        def actualizar_reloj_dominio(self, momento: datetime) -> None:
            _ = momento

        def listar_episodios_en_cola(self):  # type: ignore[no-untyped-def]
            return []

        def listar_claves_alerta_excedido(self) -> set[tuple[str, int]]:
            return set()

        def obtener_ultima_saturacion_en(self) -> datetime | None:
            return None

        def registrar_evaluacion_temporal(self, resultado) -> None:  # type: ignore[no-untyped-def]
            _ = resultado

        def guardar_episodio(self, episodio, cambio=None) -> None:  # type: ignore[no-untyped-def]
            _ = (episodio, cambio)

        def registrar_cambio_estado(self, cambio) -> None:  # type: ignore[no-untyped-def]
            _ = cambio

        def obtener_episodio(self, paciente_id: str):  # type: ignore[no-untyped-def]
            _ = paciente_id
            return None

        def obtener_evento_original(self, event_id: str):  # type: ignore[no-untyped-def]
            _ = event_id
            return None

        def registrar_evento_recibido(self, registro) -> None:  # type: ignore[no-untyped-def]
            _ = registro

        def listar_alertas(  # type: ignore[no-untyped-def]
            self, *, tipo=None, paciente_id=None, desde=None, hasta=None, limit=100
        ):
            _ = (tipo, paciente_id, desde, hasta, limit)
            return 0, []

        def asegurar_asignacion_box(self, clave, paciente_id, episodio, en_curso_desde):  # type: ignore[no-untyped-def]
            _ = (clave, paciente_id, episodio, en_curso_desde)
            return None

        def registrar_intento_asignacion(self, intento) -> None:  # type: ignore[no-untyped-def]
            _ = intento

        def listar_intentos_asignacion(self, clave: str):  # type: ignore[no-untyped-def]
            _ = clave
            return []

        def obtener_asignacion_box(self, clave: str):  # type: ignore[no-untyped-def]
            _ = clave
            return None

        def buscar_box_activo(self, box: str):  # type: ignore[no-untyped-def]
            _ = box
            return None

        def reclamar_asignacion_box(self, clave, paciente_id, episodio, en_curso_desde):  # type: ignore[no-untyped-def]
            _ = (clave, paciente_id, episodio, en_curso_desde)
            return None

        def actualizar_cierre_asignacion(self, clave, estado, box, ultimo_error):  # type: ignore[no-untyped-def]
            _ = (clave, estado, box, ultimo_error)
            return None

        def registrar_alerta(self, alerta) -> None:  # type: ignore[no-untyped-def]
            _ = alerta

    class _DummyCamas:
        def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.OK,
                paciente_id=paciente_id,
                clave=clave,
                box="BOX-1",
                codigo_http=200,
                latencia_ms=1,
            )

        def consultar_estado(self) -> list[AsignacionExterna]:
            return []

    assert isinstance(_DummyClock(), Reloj)
    assert isinstance(_DummyRepo(), Repositorio)
    assert isinstance(_DummyCamas(), ConectorCamas)


def test_should_run_use_case_with_substitute_adapters_and_rollback_on_error() -> None:
    """Verify RelojFijo, RepositorioEnMemoria, and ConectorCamasFalso drive a use case."""
    from datetime import timedelta

    from tests.dobles import ConectorCamasFalso, RelojFijo, RepositorioEnMemoria

    reloj = RelojFijo(datetime(2026, 12, 17, 11, 5))
    repo = RepositorioEnMemoria()
    camas = ConectorCamasFalso(
        guion=[
            ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.TIMEOUT,
                paciente_id="PAC-100",
                clave="box:PAC-100:EV-1",
                latencia_ms=3000,
            ),
            ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.OK,
                paciente_id="PAC-100",
                clave="box:PAC-100:EV-1",
                box="BOX-4",
                codigo_http=200,
                latencia_ms=25,
            ),
        ]
    )

    assert isinstance(reloj, Reloj)
    assert isinstance(repo, Repositorio)
    assert isinstance(camas, ConectorCamas)

    def _sample_use_case(r: Repositorio, c: ConectorCamas, clk: Reloj) -> str:
        def _commit_clock(tx: Repositorio) -> None:
            tx.actualizar_reloj_dominio(clk.ahora())

        r.ejecutar_en_transaccion(_commit_clock)
        first = c.asignar_box("PAC-100", "box:PAC-100:EV-1")
        if first.estado == EstadoIntentoCamas.TIMEOUT:
            second = c.asignar_box("PAC-100", "box:PAC-100:EV-1")
            assert second.box is not None
            return second.box
        raise AssertionError("Expected first attempt to time out")

    box = _sample_use_case(repo, camas, reloj)
    assert box == "BOX-4"
    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 17, 11, 5)

    reloj.avanzar(timedelta(minutes=5))
    assert reloj.ahora() == datetime(2026, 12, 17, 11, 10)

    # Atomic rollback in RepositorioEnMemoria
    try:
        def _failing_tx(tx: Repositorio) -> None:
            tx.actualizar_reloj_dominio(datetime(2026, 12, 17, 12, 0))
            raise RuntimeError("boom")

        repo.ejecutar_en_transaccion(_failing_tx)
    except RuntimeError:
        pass

    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 17, 11, 5)


def test_should_enforce_naive_clock_and_monotonic_domain_clock_in_doubles() -> None:
    """Verify RelojFijo requires naive datetimes and RepositorioEnMemoria tracks temporal ops."""
    from datetime import UTC, timedelta

    import pytest

    from tests.dobles import RelojFijo, RepositorioEnMemoria
    from urgencia.dominio.evaluacion import evaluar_estado_temporal
    from urgencia.dominio.modelos import EpisodioPaciente, EstadoEpisodio, TiemposObjetivo

    with pytest.raises(ValueError, match="naive"):
        RelojFijo(datetime(2026, 12, 17, 11, 5, tzinfo=UTC))

    reloj = RelojFijo(datetime(2026, 12, 17, 11, 5))
    with pytest.raises(ValueError, match="naive"):
        reloj.fijar(datetime(2026, 12, 17, 12, 0, tzinfo=UTC))

    repo = RepositorioEnMemoria()
    repo.actualizar_reloj_dominio(datetime(2026, 12, 17, 11, 30))
    repo.actualizar_reloj_dominio(datetime(2026, 12, 17, 11, 10))
    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 17, 11, 30)

    ep = EpisodioPaciente(
        paciente_id="PAC-1",
        episodio=1,
        estado=EstadoEpisodio.EN_COLA,
        llegada_en=datetime(2026, 12, 17, 10, 0),
        triage_en=datetime(2026, 12, 17, 10, 5),
        ultimo_evento_en=datetime(2026, 12, 17, 10, 5),
        categoria=4,
    )
    repo.guardar_episodio(ep)
    assert len(repo.listar_episodios_en_cola()) == 1

    resultado = evaluar_estado_temporal(
        repo.listar_episodios_en_cola(),
        datetime(2026, 12, 17, 12, 10),
        TiemposObjetivo({1: 0, 2: 15, 3: 30, 4: 60, 5: 120}),
    )
    repo.registrar_evaluacion_temporal(resultado)
    assert ("PAC-1", 1) in repo.listar_claves_alerta_excedido()
    assert repo.listar_episodios_en_cola()[0].escalada_a == 3

    reloj.avanzar(timedelta(minutes=1))
    assert reloj.ahora() == datetime(2026, 12, 17, 11, 6)


def test_should_persist_episode_and_state_change_audit_in_memory_and_rollback() -> None:
    """Verify Repositorio supports guardar_episodio with audit record and rollback."""
    from tests.dobles import RepositorioEnMemoria
    from urgencia.dominio.modelos import (
        CambioEstadoDominio,
        EpisodioPaciente,
        EstadoEpisodio,
    )

    repo = RepositorioEnMemoria()
    ep = EpisodioPaciente(
        paciente_id="PAC-900",
        episodio=1,
        estado=EstadoEpisodio.REGISTRADO,
        llegada_en=datetime(2026, 12, 17, 9, 0),
        ultimo_evento_en=datetime(2026, 12, 17, 9, 0),
    )
    cambio_llegada = CambioEstadoDominio(
        paciente_id="PAC-900",
        episodio=1,
        tipo="transicion",
        desde="",
        hasta="REGISTRADO",
        ocurrido_en=datetime(2026, 12, 17, 9, 0),
        registrado_en=datetime(2026, 12, 17, 9, 0),
        causa_tipo="evento",
        causa_id="EV-900",
    )

    def _tx_ok(tx: Repositorio) -> None:
        tx.guardar_episodio(ep, cambio_llegada)
        tx.registrar_cambio_estado(
            CambioEstadoDominio(
                paciente_id="PAC-900",
                episodio=1,
                tipo="box",
                desde="SIN_ASIGNAR",
                hasta="BOX_ASIGNADO",
                ocurrido_en=datetime(2026, 12, 17, 9, 5),
                registrado_en=datetime(2026, 12, 17, 9, 5),
                causa_tipo="comando",
                causa_id="box:PAC-900:EV-901",
            )
        )

    repo.ejecutar_en_transaccion(_tx_ok)
    assert len(repo._cambios) == 2
    assert repo._cambios[0].causa_tipo == "evento"
    assert repo._cambios[1].causa_tipo == "comando"

    try:
        def _tx_fail(tx: Repositorio) -> None:
            tx.registrar_cambio_estado(
                CambioEstadoDominio(
                    paciente_id="PAC-900",
                    episodio=1,
                    tipo="transicion",
                    desde="REGISTRADO",
                    hasta="EN_COLA",
                    ocurrido_en=datetime(2026, 12, 17, 9, 10),
                    registrado_en=datetime(2026, 12, 17, 9, 10),
                    causa_tipo="evento",
                    causa_id="EV-902",
                )
            )
            raise RuntimeError("abort")

        repo.ejecutar_en_transaccion(_tx_fail)
    except RuntimeError:
        pass

    assert len(repo._cambios) == 2


def test_should_reject_second_active_box_in_memory() -> None:
    """The in-memory close refuses a second BOX_ASIGNADO row for one label."""
    import pytest

    from tests.dobles import RepositorioEnMemoria
    from urgencia.dominio.puertos import ConflictoIntegridadError

    repo = RepositorioEnMemoria()
    momento = datetime(2026, 12, 16, 11, 0)
    repo.reclamar_asignacion_box("box:PAC-A:EV-A", "PAC-A", 1, momento)
    repo.actualizar_cierre_asignacion("box:PAC-A:EV-A", "BOX_ASIGNADO", "BOX-1", None)
    repo.reclamar_asignacion_box("box:PAC-B:EV-B", "PAC-B", 1, momento)

    activo = repo.buscar_box_activo("BOX-1")
    assert activo is not None
    assert activo.clave == "box:PAC-A:EV-A"
    with pytest.raises(ConflictoIntegridadError, match="asignacion_box.box"):
        repo.actualizar_cierre_asignacion("box:PAC-B:EV-B", "BOX_ASIGNADO", "BOX-1", None)
