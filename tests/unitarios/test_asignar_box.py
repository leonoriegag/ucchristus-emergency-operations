"""Unit tests for one-episode box assignment orchestration (HU-05-02)."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from tests.dobles import ConectorCamasFalso, RelojFijo, RepositorioEnMemoria
from urgencia.aplicacion.asignar_box import ErrorAsignarBox, asignar_box
from urgencia.dominio.modelos import (
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    TiemposObjetivo,
)
from urgencia.dominio.puertos import (
    AsignacionBoxRegistro,
    ConflictoIntegridadError,
    EstadoIntentoCamas,
    IntentoAsignacionRegistro,
    ResultadoAsignacionCamas,
)

AHORA = datetime(2026, 12, 16, 11, 5, 30)
OBJETIVOS = TiemposObjetivo()


def _episodio(
    paciente_id: str,
    categoria: int,
    triage_en: datetime,
    *,
    estado: EstadoEpisodio = EstadoEpisodio.EN_COLA,
    estado_box: EstadoBox = EstadoBox.SIN_ASIGNAR,
    box: str | None = None,
    triage_event_id: str | None = "EV-1",
    episodio: int = 1,
) -> EpisodioPaciente:
    return EpisodioPaciente(
        paciente_id=paciente_id,
        episodio=episodio,
        estado=estado,
        llegada_en=triage_en - timedelta(minutes=5),
        ultimo_evento_en=triage_en,
        categoria=categoria,
        triage_en=triage_en,
        triage_event_id=triage_event_id,
        estado_box=estado_box,
        box=box,
    )


def _ok(paciente_id: str, clave: str, box: str = "BOX-3") -> ResultadoAsignacionCamas:
    return ResultadoAsignacionCamas(
        estado=EstadoIntentoCamas.OK,
        paciente_id=paciente_id,
        clave=clave,
        box=box,
        codigo_http=200,
        latencia_ms=5,
    )


def _fallo(
    paciente_id: str, clave: str, estado: EstadoIntentoCamas
) -> ResultadoAsignacionCamas:
    return ResultadoAsignacionCamas(
        estado=estado,
        paciente_id=paciente_id,
        clave=clave,
        codigo_http=503 if estado is EstadoIntentoCamas.HTTP_503 else 400,
        latencia_ms=5,
    )


def _poner_asignacion(repo: RepositorioEnMemoria, fila: AsignacionBoxRegistro) -> None:
    repo._asignaciones[fila.clave] = fila


def _asignar(
    repo: RepositorioEnMemoria,
    camas: ConectorCamasFalso | object,
    *,
    paciente_id: str | None = None,
    reloj: RelojFijo | None = None,
    ttl_seg: int = 30,
) -> object:
    return asignar_box(
        repo,
        camas,  # type: ignore[arg-type]
        reloj or RelojFijo(AHORA),
        OBJETIVOS,
        paciente_id=paciente_id,
        reintentos_max=2,
        ttl_seg=ttl_seg,
    )


def test_should_claim_only_highest_priority_episode_when_patient_omitted() -> None:
    """Automatic selection assigns one episode and leaves the rest SIN_ASIGNAR."""
    repo = RepositorioEnMemoria()
    repo.actualizar_reloj_dominio(datetime(2026, 12, 16, 11, 0))
    alto = _episodio("PAC-HIGH", 2, datetime(2026, 12, 16, 11, 0))
    medio = _episodio("PAC-MID", 3, datetime(2026, 12, 16, 10, 0), triage_event_id="EV-M")
    bajo = _episodio("PAC-LOW", 4, datetime(2026, 12, 16, 9, 0), triage_event_id="EV-L")
    for ep in (bajo, medio, alto):
        repo.guardar_episodio(ep)
    camas = ConectorCamasFalso(guion=[_ok("PAC-HIGH", "box:PAC-HIGH:EV-1", "BOX-1")])

    resultado = _asignar(repo, camas)

    assert resultado.paciente_id == "PAC-HIGH"
    assert resultado.estado == "asignado"
    assert resultado.box == "BOX-1"
    assert resultado.clave == "box:PAC-HIGH:EV-1"
    assert len(camas.llamadas) == 1
    assert repo.obtener_episodio("PAC-HIGH").estado is EstadoEpisodio.EN_COLA
    assert repo.obtener_episodio("PAC-HIGH").estado_box is EstadoBox.BOX_ASIGNADO
    assert repo.obtener_episodio("PAC-MID").estado_box is EstadoBox.SIN_ASIGNAR
    assert repo.obtener_episodio("PAC-LOW").estado_box is EstadoBox.SIN_ASIGNAR
    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 16, 11, 0)
    cambios = [c for c in repo._cambios if c.tipo == "box"]
    assert len(cambios) == 1
    assert cambios[0].desde == "SIN_ASIGNAR"
    assert cambios[0].hasta == "BOX_ASIGNADO"
    assert cambios[0].causa_tipo == "comando"
    assert cambios[0].causa_id == "box:PAC-HIGH:EV-1"


def test_should_break_equal_priority_by_paciente_id() -> None:
    """Equal category and wait select the lexicographically smaller paciente_id."""
    repo = RepositorioEnMemoria()
    corte = datetime(2026, 12, 16, 10, 0)
    repo.guardar_episodio(_episodio("PAC-200", 3, corte, triage_event_id="EV-200"))
    repo.guardar_episodio(_episodio("PAC-100", 3, corte, triage_event_id="EV-100"))
    camas = ConectorCamasFalso(guion=[_ok("PAC-100", "box:PAC-100:EV-100", "BOX-1")])

    resultado = _asignar(repo, camas)

    assert resultado.paciente_id == "PAC-100"
    assert repo.obtener_episodio("PAC-200").estado_box is EstadoBox.SIN_ASIGNAR
    assert camas.llamadas == [("PAC-100", "box:PAC-100:EV-100")]


def test_should_assign_named_lower_priority_patient() -> None:
    """An explicit paciente_id does not yield to a higher-priority episode."""
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(_episodio("PAC-HIGH", 2, datetime(2026, 12, 16, 11, 0)))
    repo.guardar_episodio(
        _episodio("PAC-LOW", 5, datetime(2026, 12, 16, 8, 0), triage_event_id="EV-L")
    )
    camas = ConectorCamasFalso(guion=[_ok("PAC-LOW", "box:PAC-LOW:EV-L", "BOX-9")])

    resultado = _asignar(repo, camas, paciente_id="PAC-LOW")

    assert resultado.paciente_id == "PAC-LOW"
    assert resultado.box == "BOX-9"
    assert repo.obtener_episodio("PAC-HIGH").estado_box is EstadoBox.SIN_ASIGNAR


def test_should_skip_assigned_episode_and_return_stored_box_without_bed_call() -> None:
    """BOX_ASIGNADO is skipped automatically, and a repeat does not call the bed system."""
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(
        _episodio(
            "PAC-A",
            2,
            datetime(2026, 12, 16, 11, 0),
            estado_box=EstadoBox.BOX_ASIGNADO,
            box="BOX-3",
        )
    )
    repo.guardar_episodio(
        _episodio("PAC-B", 3, datetime(2026, 12, 16, 10, 0), triage_event_id="EV-B")
    )
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave="box:PAC-A:EV-1",
            paciente_id="PAC-A",
            episodio=1,
            estado="BOX_ASIGNADO",
            box="BOX-3",
            total_intentos=1,
            ultimo_error=None,
            en_curso_desde=AHORA,
        ),
    )
    camas = ConectorCamasFalso(guion=[_ok("PAC-B", "box:PAC-B:EV-B", "BOX-2")])

    elegido = _asignar(repo, camas)
    assert elegido.paciente_id == "PAC-B"
    repetido = _asignar(repo, camas, paciente_id="PAC-A")

    assert repetido.estado == "asignado"
    assert repetido.box == "BOX-3"
    assert repetido.clave == "box:PAC-A:EV-1"
    assert camas.llamadas == [("PAC-B", "box:PAC-B:EV-B")]


def test_should_raise_sin_elegible_when_nobody_can_be_claimed() -> None:
    """Automatic selection with no eligible episode does not call the bed system."""
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(
        _episodio(
            "PAC-A",
            2,
            datetime(2026, 12, 16, 11, 0),
            estado_box=EstadoBox.BOX_ASIGNADO,
            box="BOX-1",
        )
    )
    camas = ConectorCamasFalso()

    with pytest.raises(ErrorAsignarBox) as exc:
        _asignar(repo, camas)

    assert exc.value.codigo == "sin_elegible"
    assert camas.llamadas == []


def test_should_reject_unknown_not_waiting_and_missing_triage_event() -> None:
    """Explicit targets that cannot be assigned fail before any bed call."""
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(
        _episodio(
            "PAC-REG",
            3,
            datetime(2026, 12, 16, 10, 0),
            estado=EstadoEpisodio.REGISTRADO,
        )
    )
    repo.guardar_episodio(
        _episodio("PAC-SIN", 3, datetime(2026, 12, 16, 10, 0), triage_event_id=None)
    )
    camas = ConectorCamasFalso()

    with pytest.raises(ErrorAsignarBox) as desconocido:
        _asignar(repo, camas, paciente_id="NOBODY")
    with pytest.raises(ErrorAsignarBox) as fuera:
        _asignar(repo, camas, paciente_id="PAC-REG")
    with pytest.raises(ErrorAsignarBox) as sin_triage:
        _asignar(repo, camas, paciente_id="PAC-SIN")

    assert desconocido.value.codigo == "paciente_desconocido"
    assert fuera.value.codigo == "paciente_no_en_cola"
    assert sin_triage.value.codigo == "paciente_no_en_cola"
    assert camas.llamadas == []


def test_should_reject_fresh_lock_and_reuse_clave_after_ttl() -> None:
    """A live EN_CURSO lock blocks the episode; an expired lock continues numero_intento."""
    repo = RepositorioEnMemoria()
    ep = _episodio("PAC-201", 3, datetime(2026, 12, 16, 10, 0), triage_event_id="EV-0005")
    repo.guardar_episodio(ep)
    clave = "box:PAC-201:EV-0005"
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave=clave,
            paciente_id="PAC-201",
            episodio=1,
            estado="EN_CURSO",
            box=None,
            total_intentos=1,
            ultimo_error="timeout",
            en_curso_desde=AHORA,
        ),
    )
    repo.registrar_intento_asignacion(
        IntentoAsignacionRegistro(
            clave=clave,
            numero_intento=1,
            resultado=EstadoIntentoCamas.TIMEOUT,
            codigo_http=None,
            latencia_ms=3000,
            box=None,
            creado_en=AHORA,
        )
    )
    camas = ConectorCamasFalso(guion=[_ok("PAC-201", clave, "BOX-3")])

    with pytest.raises(ErrorAsignarBox) as fresco:
        _asignar(repo, camas, paciente_id="PAC-201")
    assert fresco.value.codigo == "asignacion_en_curso"
    assert camas.llamadas == []

    _poner_asignacion(
        repo,
        replace(repo.obtener_asignacion_box(clave), en_curso_desde=AHORA - timedelta(seconds=30)),
    )
    resultado = _asignar(repo, camas, paciente_id="PAC-201")

    assert resultado.clave == clave
    assert resultado.box == "BOX-3"
    numeros = [i.numero_intento for i in repo.listar_intentos_asignacion(clave)]
    assert numeros == [1, 2]


def test_should_mark_pending_once_and_keep_priority_when_retries_exhaust() -> None:
    """Three timeouts set PENDIENTE_DE_BOX, one alert, and do not change clinical fields."""
    repo = RepositorioEnMemoria()
    ep = _episodio("PAC-201", 3, datetime(2026, 12, 16, 10, 0), triage_event_id="EV-0005")
    repo.guardar_episodio(ep)
    clave = "box:PAC-201:EV-0005"
    guion = [_fallo("PAC-201", clave, EstadoIntentoCamas.TIMEOUT) for _ in range(6)]
    camas = ConectorCamasFalso(guion=guion)

    primero = _asignar(repo, camas, paciente_id="PAC-201")
    segundo = _asignar(repo, camas, paciente_id="PAC-201")

    assert primero.estado == "pendiente_de_box"
    assert primero.box is None
    assert primero.intentos == 3
    assert primero.ultimo_error == "timeout"
    assert segundo.intentos == 6
    paciente = repo.obtener_episodio("PAC-201")
    assert paciente.estado is EstadoEpisodio.EN_COLA
    assert paciente.estado_box is EstadoBox.PENDIENTE_DE_BOX
    assert paciente.categoria == 3
    assert paciente.escalada_a is None
    assert paciente.triage_en == ep.triage_en
    total, alertas = repo.listar_alertas(tipo="pendiente_de_box")
    assert total == 1
    assert alertas[0].paciente_id == "PAC-201"
    assert "pendiente_de_box:PAC-201:1" in repo._alertas
    assert len([c for c in repo._cambios if c.tipo == "box"]) == 1
    assert len(camas.llamadas) == 6


def test_should_stop_on_non_retryable_bed_outcome() -> None:
    """HTTP 4xx and respuesta_invalida become PENDIENTE_DE_BOX after one attempt."""
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(_episodio("PAC-4", 3, datetime(2026, 12, 16, 10, 0)))
    repo.guardar_episodio(
        _episodio("PAC-INV", 3, datetime(2026, 12, 16, 10, 0), triage_event_id="EV-I")
    )
    camas = ConectorCamasFalso(
        guion=[
            _fallo("PAC-4", "box:PAC-4:EV-1", EstadoIntentoCamas.HTTP_4XX),
            _fallo("PAC-INV", "box:PAC-INV:EV-I", EstadoIntentoCamas.RESPUESTA_INVALIDA),
        ]
    )

    cuatro = _asignar(repo, camas, paciente_id="PAC-4")
    invalida = _asignar(repo, camas, paciente_id="PAC-INV")

    assert cuatro.ultimo_error == "http_4xx"
    assert invalida.ultimo_error == "respuesta_invalida"
    assert cuatro.intentos == 1
    assert invalida.intentos == 1
    assert len(camas.llamadas) == 2


def test_should_annul_assignment_when_episode_leaves_queue_during_call() -> None:
    """A patient who leaves EN_COLA during the bed call is not updated by close."""
    repo = RepositorioEnMemoria()
    ep = _episodio("PAC-201", 3, datetime(2026, 12, 16, 10, 0))
    repo.guardar_episodio(ep)

    class _SaleDeCola:
        def __init__(self) -> None:
            self.llamadas: list[tuple[str, str]] = []

        def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
            self.llamadas.append((paciente_id, clave))
            actual = repo.obtener_episodio(paciente_id)
            assert actual is not None
            repo.guardar_episodio(replace(actual, estado=EstadoEpisodio.EN_ATENCION))
            return _ok(paciente_id, clave, "BOX-8")

        def consultar_estado(self) -> list[object]:
            return []

    camas = _SaleDeCola()
    with pytest.raises(ErrorAsignarBox) as exc:
        _asignar(repo, camas, paciente_id="PAC-201")

    assert exc.value.codigo == "episodio_ya_no_en_cola"
    paciente = repo.obtener_episodio("PAC-201")
    assert paciente.estado is EstadoEpisodio.EN_ATENCION
    assert paciente.estado_box is EstadoBox.SIN_ASIGNAR
    assert paciente.box is None
    assert repo.obtener_asignacion_box("box:PAC-201:EV-1").estado == "ANULADA"


def test_should_keep_original_box_when_later_success_returns_another_label() -> None:
    """A conflicting label does not replace the stored box and emits one alert."""
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(
        _episodio(
            "PAC-201",
            3,
            datetime(2026, 12, 16, 10, 0),
            triage_event_id="EV-0005",
            estado_box=EstadoBox.PENDIENTE_DE_BOX,
            box="BOX-3",
        )
    )
    clave = "box:PAC-201:EV-0005"
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave=clave,
            paciente_id="PAC-201",
            episodio=1,
            estado="PENDIENTE_DE_BOX",
            box="BOX-3",
            total_intentos=1,
            ultimo_error="timeout",
            en_curso_desde=AHORA - timedelta(minutes=5),
        ),
    )
    camas = ConectorCamasFalso(guion=[_ok("PAC-201", clave, "BOX-4")])

    resultado = _asignar(repo, camas, paciente_id="PAC-201")

    assert resultado.estado == "asignado"
    assert resultado.box == "BOX-3"
    assert repo.obtener_episodio("PAC-201").box == "BOX-3"
    assert repo.obtener_episodio("PAC-201").estado_box is EstadoBox.BOX_ASIGNADO
    total, _alertas = repo.listar_alertas(tipo="inconsistencia_camas")
    assert total == 1
    assert f"inconsistencia_camas:{clave}:BOX-4" in repo._alertas


def test_should_raise_conflicto_episodio_without_calling_beds() -> None:
    """A second clave for the same episode is rejected before any bed call."""
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(_episodio("PAC-201", 3, datetime(2026, 12, 16, 10, 0)))
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave="box:PAC-201:OTRA",
            paciente_id="PAC-201",
            episodio=1,
            estado="PENDIENTE_DE_BOX",
            box=None,
            total_intentos=1,
            ultimo_error="timeout",
            en_curso_desde=AHORA - timedelta(minutes=5),
        ),
    )
    camas = ConectorCamasFalso()

    with pytest.raises(ErrorAsignarBox) as exc:
        _asignar(repo, camas, paciente_id="PAC-201")

    assert exc.value.codigo == "conflicto_episodio"
    assert camas.llamadas == []


def _ocupante_box_1(repo: RepositorioEnMemoria) -> None:
    triage = datetime(2026, 12, 16, 10, 0)
    repo.guardar_episodio(
        _episodio(
            "PAC-A",
            2,
            triage,
            triage_event_id="EV-A",
            estado_box=EstadoBox.BOX_ASIGNADO,
            box="BOX-1",
        )
    )
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave="box:PAC-A:EV-A",
            paciente_id="PAC-A",
            episodio=1,
            estado="BOX_ASIGNADO",
            box="BOX-1",
            total_intentos=1,
            ultimo_error=None,
            en_curso_desde=AHORA - timedelta(minutes=5),
        ),
    )


def test_should_leave_claimant_pending_when_returned_label_is_already_active() -> None:
    """A label already BOX_ASIGNADO to another episode is not confirmed."""
    repo = RepositorioEnMemoria()
    repo.actualizar_reloj_dominio(datetime(2026, 12, 16, 10, 0))
    _ocupante_box_1(repo)
    repo.guardar_episodio(
        _episodio("PAC-B", 3, datetime(2026, 12, 16, 10, 0), triage_event_id="EV-B")
    )
    clave = "box:PAC-B:EV-B"
    camas = ConectorCamasFalso(guion=[_ok("PAC-B", clave, "BOX-1")])

    resultado = _asignar(repo, camas, paciente_id="PAC-B")

    assert resultado.estado == "pendiente_de_box"  # type: ignore[attr-defined]
    assert resultado.box is None  # type: ignore[attr-defined]
    assert resultado.ultimo_error == "box_ocupado"  # type: ignore[attr-defined]
    assert resultado.clave == clave  # type: ignore[attr-defined]
    paciente = repo.obtener_episodio("PAC-B")
    assert paciente is not None
    assert paciente.estado is EstadoEpisodio.EN_COLA
    assert paciente.estado_box is EstadoBox.PENDIENTE_DE_BOX
    assert paciente.box is None
    fila = repo.obtener_asignacion_box(clave)
    assert fila is not None
    assert fila.estado == "PENDIENTE_DE_BOX"
    assert fila.box is None
    assert fila.ultimo_error == "box_ocupado"
    ocupante = repo.obtener_episodio("PAC-A")
    assert ocupante is not None
    assert ocupante.estado_box is EstadoBox.BOX_ASIGNADO
    assert ocupante.box == "BOX-1"
    assert repo.obtener_asignacion_box("box:PAC-A:EV-A").box == "BOX-1"  # type: ignore[union-attr]
    alerta = repo._alertas[f"inconsistencia_camas:{clave}:box_ocupado:BOX-1"]
    assert alerta.tipo == "inconsistencia_camas"
    assert alerta.datos["paciente_id_ocupante"] == "PAC-A"
    assert alerta.datos["episodio_ocupante"] == 1
    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 16, 10, 0)
    auditoria = [c for c in repo._cambios if c.tipo == "box" and c.paciente_id == "PAC-B"]
    assert len(auditoria) == 1
    assert auditoria[0].desde == "SIN_ASIGNAR"
    assert auditoria[0].hasta == "PENDIENTE_DE_BOX"
    assert auditoria[0].causa_tipo == "comando"
    assert auditoria[0].causa_id == clave


def test_should_reuse_clave_without_second_alert_when_occupied_label_repeats() -> None:
    """A second collision keeps the same clave and does not append another alert or audit row."""
    repo = RepositorioEnMemoria()
    _ocupante_box_1(repo)
    repo.guardar_episodio(
        _episodio("PAC-B", 3, datetime(2026, 12, 16, 10, 0), triage_event_id="EV-B")
    )
    clave = "box:PAC-B:EV-B"
    camas = ConectorCamasFalso(
        guion=[_ok("PAC-B", clave, "BOX-1"), _ok("PAC-B", clave, "BOX-1")]
    )

    _asignar(repo, camas, paciente_id="PAC-B")
    cambios = len([c for c in repo._cambios if c.tipo == "box" and c.paciente_id == "PAC-B"])
    _asignar(repo, camas, paciente_id="PAC-B")

    assert camas.llamadas == [("PAC-B", clave), ("PAC-B", clave)]
    assert len(repo._alertas) == 1
    assert f"inconsistencia_camas:{clave}:box_ocupado:BOX-1" in repo._alertas
    auditoria = [c for c in repo._cambios if c.tipo == "box" and c.paciente_id == "PAC-B"]
    assert len(auditoria) == cambios


def test_should_keep_stored_box_when_returned_label_is_held_by_another() -> None:
    """A stored box stays confirmed even if the new label is already active elsewhere."""
    repo = RepositorioEnMemoria()
    _ocupante_box_1(repo)
    repo.guardar_episodio(
        _episodio(
            "PAC-201",
            3,
            datetime(2026, 12, 16, 10, 0),
            triage_event_id="EV-0005",
            estado_box=EstadoBox.PENDIENTE_DE_BOX,
            box="BOX-3",
        )
    )
    clave = "box:PAC-201:EV-0005"
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave=clave,
            paciente_id="PAC-201",
            episodio=1,
            estado="PENDIENTE_DE_BOX",
            box="BOX-3",
            total_intentos=1,
            ultimo_error="timeout",
            en_curso_desde=AHORA - timedelta(minutes=5),
        ),
    )
    camas = ConectorCamasFalso(guion=[_ok("PAC-201", clave, "BOX-1")])

    resultado = _asignar(repo, camas, paciente_id="PAC-201")

    assert resultado.estado == "asignado"  # type: ignore[attr-defined]
    assert resultado.box == "BOX-3"  # type: ignore[attr-defined]
    assert repo.obtener_episodio("PAC-201").box == "BOX-3"  # type: ignore[union-attr]
    assert repo.obtener_episodio("PAC-201").estado_box is EstadoBox.BOX_ASIGNADO  # type: ignore[union-attr]


def test_should_keep_stored_box_when_that_label_is_already_active() -> None:
    """The index backstop must not clear a box the row already stored."""
    repo = RepositorioEnMemoria()
    repo.guardar_episodio(
        _episodio(
            "PAC-C",
            2,
            datetime(2026, 12, 16, 10, 0),
            triage_event_id="EV-C",
            estado_box=EstadoBox.BOX_ASIGNADO,
            box="BOX-3",
        )
    )
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave="box:PAC-C:EV-C",
            paciente_id="PAC-C",
            episodio=1,
            estado="BOX_ASIGNADO",
            box="BOX-3",
            total_intentos=1,
            ultimo_error=None,
            en_curso_desde=AHORA - timedelta(minutes=5),
        ),
    )
    repo.guardar_episodio(
        _episodio(
            "PAC-201",
            3,
            datetime(2026, 12, 16, 10, 0),
            triage_event_id="EV-0005",
            estado_box=EstadoBox.PENDIENTE_DE_BOX,
            box="BOX-3",
        )
    )
    clave = "box:PAC-201:EV-0005"
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave=clave,
            paciente_id="PAC-201",
            episodio=1,
            estado="PENDIENTE_DE_BOX",
            box="BOX-3",
            total_intentos=1,
            ultimo_error="timeout",
            en_curso_desde=AHORA - timedelta(minutes=5),
        ),
    )
    camas = ConectorCamasFalso(guion=[_ok("PAC-201", clave, "BOX-1")])

    with pytest.raises(ErrorAsignarBox) as exc:
        _asignar(repo, camas, paciente_id="PAC-201")

    assert exc.value.codigo == "conflicto_integridad"
    fila = repo.obtener_asignacion_box(clave)
    assert fila is not None
    assert fila.box == "BOX-3"
    assert repo.obtener_episodio("PAC-201").box == "BOX-3"  # type: ignore[union-attr]
    assert f"inconsistencia_camas:{clave}:box_ocupado:BOX-1" not in repo._alertas


def test_should_confirm_label_when_other_row_is_only_pending() -> None:
    """PENDIENTE_DE_BOX with a null box does not occupy the returned label."""
    repo = RepositorioEnMemoria()
    triage = datetime(2026, 12, 16, 10, 0)
    repo.guardar_episodio(
        _episodio(
            "PAC-A",
            2,
            triage,
            triage_event_id="EV-A",
            estado_box=EstadoBox.PENDIENTE_DE_BOX,
        )
    )
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave="box:PAC-A:EV-A",
            paciente_id="PAC-A",
            episodio=1,
            estado="PENDIENTE_DE_BOX",
            box=None,
            total_intentos=1,
            ultimo_error="timeout",
            en_curso_desde=AHORA - timedelta(minutes=5),
        ),
    )
    repo.guardar_episodio(_episodio("PAC-B", 3, triage, triage_event_id="EV-B"))
    clave = "box:PAC-B:EV-B"
    camas = ConectorCamasFalso(guion=[_ok("PAC-B", clave, "BOX-1")])

    resultado = _asignar(repo, camas, paciente_id="PAC-B")

    assert resultado.estado == "asignado"  # type: ignore[attr-defined]
    assert resultado.box == "BOX-1"  # type: ignore[attr-defined]
    assert repo.obtener_episodio("PAC-B").estado_box is EstadoBox.BOX_ASIGNADO  # type: ignore[union-attr]


def test_should_confirm_label_when_other_assignment_is_annulled() -> None:
    """ANULADA does not occupy a label, even when that row stored one."""
    repo = RepositorioEnMemoria()
    triage = datetime(2026, 12, 16, 10, 0)
    repo.guardar_episodio(
        _episodio("PAC-A", 2, triage, triage_event_id="EV-A", estado=EstadoEpisodio.EN_ATENCION)
    )
    _poner_asignacion(
        repo,
        AsignacionBoxRegistro(
            clave="box:PAC-A:EV-A",
            paciente_id="PAC-A",
            episodio=1,
            estado="ANULADA",
            box="BOX-1",
            total_intentos=1,
            ultimo_error=None,
            en_curso_desde=AHORA - timedelta(minutes=5),
        ),
    )
    repo.guardar_episodio(_episodio("PAC-B", 3, triage, triage_event_id="EV-B"))
    clave = "box:PAC-B:EV-B"
    camas = ConectorCamasFalso(guion=[_ok("PAC-B", clave, "BOX-1")])

    resultado = _asignar(repo, camas, paciente_id="PAC-B")

    assert resultado.estado == "asignado"  # type: ignore[attr-defined]
    assert resultado.box == "BOX-1"  # type: ignore[attr-defined]
    assert repo.obtener_asignacion_box("box:PAC-A:EV-A").estado == "ANULADA"  # type: ignore[union-attr]


class _FallaPrimeraConfirmacion(RepositorioEnMemoria):
    """Hide the active holder once so the confirming update hits the unique index."""

    def __init__(self) -> None:
        super().__init__()
        self.busquedas = 0

    def buscar_box_activo(self, box: str) -> AsignacionBoxRegistro | None:
        self.busquedas += 1
        if self.busquedas == 1:
            return None
        return super().buscar_box_activo(box)

    def actualizar_cierre_asignacion(
        self,
        clave: str,
        estado: str,
        box: str | None,
        ultimo_error: str | None,
    ) -> AsignacionBoxRegistro:
        if estado == "BOX_ASIGNADO" and box is not None:
            raise ConflictoIntegridadError(
                f"UNIQUE constraint failed: asignacion_box.box ({box})",
                codigo="conflicto_integridad",
            )
        return super().actualizar_cierre_asignacion(clave, estado, box, ultimo_error)


def test_should_retry_close_as_occupied_when_confirming_update_conflicts() -> None:
    """A rolled-back confirming update is rewritten as box_ocupado."""
    repo = _FallaPrimeraConfirmacion()
    _ocupante_box_1(repo)
    repo.guardar_episodio(
        _episodio("PAC-B", 3, datetime(2026, 12, 16, 10, 0), triage_event_id="EV-B")
    )
    clave = "box:PAC-B:EV-B"
    camas = ConectorCamasFalso(guion=[_ok("PAC-B", clave, "BOX-1")])

    resultado = _asignar(repo, camas, paciente_id="PAC-B")

    assert resultado.ultimo_error == "box_ocupado"  # type: ignore[attr-defined]
    assert repo.obtener_asignacion_box(clave).estado == "PENDIENTE_DE_BOX"  # type: ignore[union-attr]
    assert repo.obtener_asignacion_box(clave).box is None  # type: ignore[union-attr]
    assert repo.busquedas == 2
