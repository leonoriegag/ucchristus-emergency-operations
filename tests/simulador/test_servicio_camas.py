"""In-memory bed simulator assignment behavior."""

import threading

import pytest

from simulador_camas.config import SimuladorConfig
from simulador_camas.servicio import ControlInvalido, ServicioCamas


def _config(**overrides: object) -> SimuladorConfig:
    values: dict[str, object] = {
        "SEMILLA": 1,
        "MODO_RAPIDO": False,
        "CANTIDAD_BOXES": 8,
        "PROB_FALLO": 0.0,
        "LATENCIA_MAX_SEG": 0.0,
    }
    values.update(overrides)
    return SimuladorConfig(_env_file=None, **values)


def _servicio(**overrides: object) -> tuple[ServicioCamas, list[float]]:
    esperas: list[float] = []
    servicio = ServicioCamas(_config(**overrides), dormir=esperas.append)
    return servicio, esperas


def test_should_reuse_box_1_after_pool_wrap_while_first_clave_still_holds_it() -> None:
    """Pool wrap reuses BOX-1 without releasing the first clave."""
    servicio, _esperas = _servicio(CANTIDAD_BOXES=2)

    primero = servicio.asignar("PAC-1", "clave-1")
    servicio.asignar("PAC-2", "clave-2")
    tercero = servicio.asignar("PAC-3", "clave-3")
    repetido = servicio.asignar("PAC-1", "clave-1")

    assert primero.box == "BOX-1"
    assert tercero.box == "BOX-1"
    assert repetido.box == "BOX-1"
    assert repetido.paciente_id == "PAC-1"


def test_should_return_box_1_when_first_clave_succeeds() -> None:
    """Verify the first successful clave receives BOX-1 and one stored row."""
    servicio, _esperas = _servicio()

    resultado = servicio.asignar("PAC-201", "clave-a")

    assert resultado.codigo_http == 200
    assert resultado.paciente_id == "PAC-201"
    assert resultado.box == "BOX-1"
    assert servicio.listar_asignaciones() == [
        {"clave": "clave-a", "paciente_id": "PAC-201", "box": "BOX-1"}
    ]


def test_should_keep_one_row_when_clave_is_repeated_with_another_paciente() -> None:
    """Verify a repeated clave returns the stored pair and does not advance the pool."""
    servicio, _esperas = _servicio()

    primero = servicio.asignar("PAC-201", "clave-a")
    repetido = servicio.asignar("PAC-999", "clave-a")
    siguiente = servicio.asignar("PAC-202", "clave-b")

    assert repetido.codigo_http == 200
    assert repetido.paciente_id == "PAC-201"
    assert repetido.box == primero.box
    assert servicio.listar_asignaciones()[0]["clave"] == "clave-a"
    assert len(servicio.listar_asignaciones()) == 2
    assert siguiente.box == "BOX-2"


def test_should_leave_pool_on_box_1_when_first_attempt_fails() -> None:
    """Verify HTTP 503 does not store the clave or consume a box label."""
    servicio, _esperas = _servicio(PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)

    fallo = servicio.asignar("PAC-201", "clave-fallo")
    exito = servicio.asignar("PAC-202", "clave-ok")

    assert fallo.codigo_http == 503
    assert fallo.box is None
    assert all(fila["clave"] != "clave-fallo" for fila in servicio.listar_asignaciones())
    assert exito.codigo_http == 200
    assert exito.box == "BOX-1"


def test_should_reproduce_failure_latency_and_box_order_when_seed_matches() -> None:
    """Verify two seeded services produce the same outcomes for the same new claves."""
    primero, esperas_primero = _servicio(PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)
    segundo, esperas_segundo = _servicio(PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)
    claves = ["clave-1", "clave-2", "clave-3"]

    resultados_primero = [primero.asignar(f"PAC-{i}", clave) for i, clave in enumerate(claves)]
    resultados_segundo = [segundo.asignar(f"PAC-{i}", clave) for i, clave in enumerate(claves)]

    assert [(r.codigo_http, r.box) for r in resultados_primero] == [
        (r.codigo_http, r.box) for r in resultados_segundo
    ]
    assert esperas_primero == esperas_segundo
    assert resultados_primero[0].codigo_http == 503
    assert resultados_primero[1].box == "BOX-1"


def test_should_not_advance_seed_when_stored_clave_is_replayed() -> None:
    """Verify an idempotent replay does not change later seeded outcomes."""
    con_replay, esperas_replay = _servicio(SEMILLA=3, PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)
    sin_replay, esperas_directo = _servicio(SEMILLA=3, PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)

    primero = con_replay.asignar("PAC-201", "clave-a")
    assert primero.codigo_http == 200
    con_replay.asignar("PAC-999", "clave-a")
    despues = con_replay.asignar("PAC-202", "clave-b")

    directo_primero = sin_replay.asignar("PAC-201", "clave-a")
    directo_despues = sin_replay.asignar("PAC-202", "clave-b")

    assert (primero.box, despues.box) == (directo_primero.box, directo_despues.box)
    assert esperas_replay == esperas_directo


def test_should_divide_forced_delay_by_ten_when_fast_mode_is_enabled() -> None:
    """Verify MODO_RAPIDO scales a forced wait before sleeping."""
    servicio, esperas = _servicio(MODO_RAPIDO=True)

    servicio.aplicar_control(campos={"retardo_seg"}, retardo_seg=4)
    resultado = servicio.asignar("PAC-201", "clave-a")

    assert resultado.codigo_http == 200
    assert esperas == [0.4]


def test_should_assign_once_after_two_forced_failures() -> None:
    """Verify forced HTTP 503 responses do not store a clave or advance the pool."""
    servicio, _esperas = _servicio()

    servicio.aplicar_control(campos={"fallos_consecutivos"}, fallos_consecutivos=2)
    primero = servicio.asignar("PAC-201", "clave-1")
    segundo = servicio.asignar("PAC-202", "clave-2")
    tercero = servicio.asignar("PAC-203", "clave-3")

    assert primero.codigo_http == 503
    assert segundo.codigo_http == 503
    assert tercero.codigo_http == 200
    assert tercero.box == "BOX-1"
    assert [fila["clave"] for fila in servicio.listar_asignaciones()] == ["clave-3"]


def test_should_use_forced_delay_when_control_sets_retardo() -> None:
    """Verify retardo_seg replaces the random wait when fast mode is off."""
    servicio, esperas = _servicio(LATENCIA_MAX_SEG=6.0, PROB_FALLO=0.2)

    servicio.aplicar_control(campos={"retardo_seg"}, retardo_seg=2)
    servicio.asignar("PAC-201", "clave-a")

    assert esperas == [2.0]


def test_should_restore_random_latency_when_retardo_is_null() -> None:
    """Verify a present null retardo_seg clears the override without moving the seed."""
    con_control, esperas_control = _servicio(PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)
    fresco, esperas_fresco = _servicio(PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)

    con_control.aplicar_control(campos={"retardo_seg"}, retardo_seg=2)
    con_control.aplicar_control(campos={"retardo_seg"}, retardo_seg=None)
    controlado = con_control.asignar("PAC-201", "clave-a")
    directo = fresco.asignar("PAC-201", "clave-a")

    assert controlado.codigo_http == directo.codigo_http
    assert controlado.box == directo.box
    assert esperas_control == esperas_fresco


def test_should_keep_delay_override_when_only_failures_are_posted() -> None:
    """Verify an omitted retardo_seg leaves the current override in place."""
    servicio, _esperas = _servicio()

    servicio.aplicar_control(campos={"retardo_seg"}, retardo_seg=2)
    estado = servicio.aplicar_control(campos={"fallos_consecutivos"}, fallos_consecutivos=1)

    assert estado == {"fallos_consecutivos": 1, "retardo_seg": 2.0}


def test_should_not_consume_seed_when_failures_are_forced() -> None:
    """Verify forced 503s leave the next random draw at the first seeded value."""
    con_control, esperas_control = _servicio(PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)
    fresco, esperas_fresco = _servicio(PROB_FALLO=0.2, LATENCIA_MAX_SEG=6.0)

    con_control.aplicar_control(campos={"fallos_consecutivos"}, fallos_consecutivos=2)
    con_control.asignar("PAC-201", "forzado-1")
    con_control.asignar("PAC-202", "forzado-2")
    con_control.aplicar_control(campos={"fallos_consecutivos"}, fallos_consecutivos=0)
    despues = con_control.asignar("PAC-203", "clave-a")
    directo = fresco.asignar("PAC-203", "clave-a")

    assert despues.codigo_http == directo.codigo_http
    assert despues.box == directo.box
    assert esperas_control[-1] == esperas_fresco[0]


def test_should_ignore_control_when_clave_is_already_stored() -> None:
    """Verify a stored clave does not wait or consume a forced failure."""
    servicio, esperas = _servicio()

    primero = servicio.asignar("PAC-201", "clave-a")
    servicio.aplicar_control(
        campos={"fallos_consecutivos", "retardo_seg"},
        fallos_consecutivos=5,
        retardo_seg=9,
    )
    repetido = servicio.asignar("PAC-999", "clave-a")
    siguiente = servicio.asignar("PAC-202", "clave-b")

    assert repetido.codigo_http == 200
    assert repetido.box == primero.box
    assert esperas == [0.0, 9.0]
    assert siguiente.codigo_http == 503


def test_should_reject_negative_control_without_changing_state() -> None:
    """Verify an invalid control value leaves the previous override in place."""
    servicio, _esperas = _servicio()
    servicio.aplicar_control(campos={"retardo_seg"}, retardo_seg=3)

    with pytest.raises(ControlInvalido):
        servicio.aplicar_control(campos={"fallos_consecutivos"}, fallos_consecutivos=-1)

    estado = servicio.aplicar_control(campos=set())
    assert estado == {"fallos_consecutivos": 0, "retardo_seg": 3.0}


def test_should_store_assignment_before_sleeping() -> None:
    """Verify GET-equivalent state includes the box while the wait is still running."""
    durante: list[list[dict[str, str]]] = []
    servicio, _esperas = _servicio()

    def dormir(_segundos: float) -> None:
        durante.append(servicio.listar_asignaciones())

    servicio._dormir = dormir
    servicio.aplicar_control(campos={"retardo_seg"}, retardo_seg=1.5)
    servicio.asignar("PAC-201", "clave-a")

    assert durante == [[{"clave": "clave-a", "paciente_id": "PAC-201", "box": "BOX-1"}]]


def test_should_wrap_box_labels_without_dropping_rows() -> None:
    """Verify the pool reuses BOX-1 and keeps every successful assignment."""
    servicio, _esperas = _servicio(CANTIDAD_BOXES=2)

    primero = servicio.asignar("PAC-201", "clave-1")
    servicio.asignar("PAC-202", "clave-2")
    tercero = servicio.asignar("PAC-203", "clave-3")
    claves = [fila["clave"] for fila in servicio.listar_asignaciones()]

    assert primero.box == "BOX-1"
    assert tercero.box == "BOX-1"
    assert claves == ["clave-1", "clave-2", "clave-3"]


def test_should_create_one_row_when_same_clave_is_assigned_concurrently() -> None:
    """Verify overlapping calls for one new clave share a single box."""
    servicio, _esperas = _servicio()
    en_espera = threading.Event()
    liberar = threading.Event()

    def dormir(_segundos: float) -> None:
        en_espera.set()
        liberar.wait(timeout=2)

    servicio._dormir = dormir
    servicio.aplicar_control(campos={"retardo_seg"}, retardo_seg=1)
    hilo = threading.Thread(target=lambda: servicio.asignar("PAC-201", "misma"))
    hilo.start()
    assert en_espera.wait(timeout=2)

    repetido = servicio.asignar("PAC-202", "misma")
    liberar.set()
    hilo.join(timeout=2)

    assert repetido.box == "BOX-1"
    assert servicio.listar_asignaciones() == [
        {"clave": "misma", "paciente_id": "PAC-201", "box": "BOX-1"}
    ]


def test_should_give_distinct_labels_when_two_claves_run_together() -> None:
    """Verify concurrent new claves receive two different next pool labels."""
    servicio, _esperas = _servicio()
    resultados: list[str | None] = []
    barrera = threading.Barrier(2)

    def trabajar(clave: str) -> None:
        barrera.wait(timeout=2)
        resultados.append(servicio.asignar("PAC-201", clave).box)

    hilos = [threading.Thread(target=trabajar, args=(clave,)) for clave in ("clave-1", "clave-2")]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=2)

    assert sorted(resultados) == ["BOX-1", "BOX-2"]
    assert len(servicio.listar_asignaciones()) == 2
