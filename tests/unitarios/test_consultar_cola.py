"""Unit tests for the read-only prioritized queue query use case (HU-02)."""

from datetime import UTC, datetime

import pytest

from tests.dobles import RelojFijo, RepositorioEnMemoria
from urgencia.aplicacion.consultar_cola import (
    ErrorReferenciaInvalida,
    ErrorReferenciaPasada,
    consultar_cola,
    tiempos_objetivo_desde_config,
)
from urgencia.dominio.modelos import (
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    TiemposObjetivo,
)


def _episodio_en_cola(
    paciente_id: str,
    categoria: int,
    triage_en: datetime,
    *,
    episodio: int = 1,
    estado: EstadoEpisodio = EstadoEpisodio.EN_COLA,
    estado_box: EstadoBox = EstadoBox.SIN_ASIGNAR,
    box: str | None = None,
) -> EpisodioPaciente:
    return EpisodioPaciente(
        paciente_id=paciente_id,
        episodio=episodio,
        estado=estado,
        llegada_en=triage_en,
        ultimo_evento_en=triage_en,
        categoria=categoria,
        triage_en=triage_en,
        triage_event_id=f"EV-{paciente_id}",
        estado_box=estado_box,
        box=box,
    )


def test_should_return_empty_queue_when_no_episodes_en_cola() -> None:
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 16, 11, 5))

    resultado = consultar_cola(repo, reloj, TiemposObjetivo())

    assert resultado.referencia == "2026-12-16T11:05"
    assert resultado.total == 0
    assert resultado.cola == []


def test_should_order_ca1_and_ca2_queue_at_11_05_deterministically() -> None:
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 16, 10, 30))
    repo.actualizar_reloj_dominio(datetime(2026, 12, 16, 10, 20))

    repo.guardar_episodio(_episodio_en_cola("PAC-101", 3, datetime(2026, 12, 16, 10, 0)))
    repo.guardar_episodio(_episodio_en_cola("PAC-102", 4, datetime(2026, 12, 16, 10, 5)))
    repo.guardar_episodio(_episodio_en_cola("PAC-103", 2, datetime(2026, 12, 16, 10, 20)))
    repo.guardar_episodio(_episodio_en_cola("PAC-104", 4, datetime(2026, 12, 16, 7, 0)))

    resultado = consultar_cola(repo, reloj, TiemposObjetivo(), referencia="2026-12-16T11:05")

    assert resultado.referencia == "2026-12-16T11:05"
    assert resultado.total == 4
    assert [item.paciente_id for item in resultado.cola] == [
        "PAC-103",
        "PAC-104",
        "PAC-101",
        "PAC-102",
    ]
    assert [item.posicion for item in resultado.cola] == [1, 2, 3, 4]

    pac_104 = resultado.cola[1]
    assert pac_104.categoria == 4
    assert pac_104.categoria_efectiva == 3
    assert pac_104.escalada is True
    assert pac_104.motivo == "escalada de C4 a C3: espera 245 min > 2 x 120 min"
    assert pac_104.triage_en == "2026-12-16T07:00"
    assert pac_104.espera_min == 245
    assert pac_104.tiempo_objetivo_min == 120
    assert pac_104.excedido is True
    assert pac_104.exceso_min == 125


def test_should_tie_break_by_paciente_id_when_category_and_wait_are_equal() -> None:
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 16, 11, 0))
    triage_time = datetime(2026, 12, 16, 10, 0)

    repo.guardar_episodio(_episodio_en_cola("PAC-200", 3, triage_time))
    repo.guardar_episodio(_episodio_en_cola("PAC-100", 3, triage_time))

    resultado = consultar_cola(repo, reloj, TiemposObjetivo(), referencia="2026-12-16T11:00")

    assert [item.paciente_id for item in resultado.cola] == ["PAC-100", "PAC-200"]
    assert resultado.cola[0].excedido is False
    assert resultado.cola[0].exceso_min == 0


def test_should_exclude_non_en_cola_and_include_box_states_in_cola() -> None:
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 16, 11, 0))
    triage_time = datetime(2026, 12, 16, 10, 0)

    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id="PAC-REG",
            episodio=1,
            estado=EstadoEpisodio.REGISTRADO,
            llegada_en=triage_time,
            ultimo_evento_en=triage_time,
        )
    )
    repo.guardar_episodio(
        _episodio_en_cola("PAC-ATN", 2, triage_time, estado=EstadoEpisodio.EN_ATENCION, box="BOX-1")
    )
    repo.guardar_episodio(
        _episodio_en_cola("PAC-CER", 2, triage_time, estado=EstadoEpisodio.CERRADO)
    )
    repo.guardar_episodio(
        _episodio_en_cola("PAC-PEND", 3, triage_time, estado_box=EstadoBox.PENDIENTE_DE_BOX)
    )
    repo.guardar_episodio(
        _episodio_en_cola("PAC-BOX", 4, triage_time, estado_box=EstadoBox.BOX_ASIGNADO, box="BOX-3")
    )

    resultado = consultar_cola(repo, reloj, TiemposObjetivo())

    assert [item.paciente_id for item in resultado.cola] == ["PAC-PEND", "PAC-BOX"]
    assert resultado.cola[0].estado_box == "PENDIENTE_DE_BOX"
    assert resultado.cola[1].estado_box == "BOX_ASIGNADO"
    assert resultado.cola[1].box == "BOX-3"


def test_should_use_max_of_operational_clock_and_domain_clock_when_referencia_omitted() -> None:
    repo = RepositorioEnMemoria()
    repo.actualizar_reloj_dominio(datetime(2026, 12, 16, 12, 0))
    reloj = RelojFijo(datetime(2026, 12, 16, 11, 30))

    resultado = consultar_cola(repo, reloj, TiemposObjetivo())
    assert resultado.referencia == "2026-12-16T12:00"

    reloj.fijar(datetime(2026, 12, 16, 12, 15))
    resultado_later = consultar_cola(repo, reloj, TiemposObjetivo())
    assert resultado_later.referencia == "2026-12-16T12:15"


def test_should_raise_referencia_pasada_when_referencia_earlier_than_domain_clock() -> None:
    repo = RepositorioEnMemoria()
    repo.actualizar_reloj_dominio(datetime(2026, 12, 16, 11, 5))
    reloj = RelojFijo(datetime(2026, 12, 16, 11, 5))

    with pytest.raises(ErrorReferenciaPasada) as exc_info:
        consultar_cola(repo, reloj, TiemposObjetivo(), referencia="2026-12-16T10:59")

    assert exc_info.value.codigo == "referencia_pasada"


@pytest.mark.parametrize(
    "bad_ref",
    ["not-a-date", "2026-12-16 11:05", "2026-12-16T11:05:00Z", "2026-12-16T11:05+00:00", ""],
)
def test_should_raise_referencia_invalida_for_malformed_timestamp(bad_ref: str) -> None:
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 16, 11, 5))

    with pytest.raises(ErrorReferenciaInvalida):
        consultar_cola(repo, reloj, TiemposObjetivo(), referencia=bad_ref)


def test_should_not_mutate_repository_state_on_repeated_queries() -> None:
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 16, 12, 0))
    repo.guardar_episodio(_episodio_en_cola("PAC-104", 4, datetime(2026, 12, 16, 7, 0)))

    first = consultar_cola(repo, reloj, TiemposObjetivo(), referencia="2026-12-16T12:00")
    second = consultar_cola(repo, reloj, TiemposObjetivo(), referencia="2026-12-16T12:00")

    assert first == second
    assert repo.obtener_episodio("PAC-104") is not None
    assert repo.obtener_episodio("PAC-104").escalada_a is None
    assert repo._alertas == {}
    assert repo._cambios == []


def test_should_build_tiempos_objetivo_from_config_mapping() -> None:
    objetivo = tiempos_objetivo_desde_config({"C1": 0, "2": 10, "C3": 60, "4": 120, "C5": 240})

    assert objetivo.para_categoria(1) == 0
    assert objetivo.para_categoria(3) == 60
    assert objetivo.para_categoria(5) == 240


def test_should_fallback_to_default_tiempos_objetivo_when_config_empty() -> None:
    objetivo = tiempos_objetivo_desde_config({})

    assert objetivo.para_categoria(1) == 0
    assert objetivo.para_categoria(2) == 10
    assert objetivo.para_categoria(3) == 60
    assert objetivo.para_categoria(4) == 120
    assert objetivo.para_categoria(5) == 240


def test_should_accept_naive_datetime_and_reject_tz_aware_referencia() -> None:
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 16, 11, 5))

    res = consultar_cola(
        repo,
        reloj,
        TiemposObjetivo(),
        referencia=datetime(2026, 12, 16, 11, 5, 42),
    )
    assert res.referencia == "2026-12-16T11:05"

    with pytest.raises(ErrorReferenciaInvalida):
        consultar_cola(
            repo,
            reloj,
            TiemposObjetivo(),
            referencia=datetime(2026, 12, 16, 11, 5, tzinfo=UTC),
        )
