"""Unit tests for the read-only consultar_alertas use case."""

from datetime import datetime, timedelta

import pytest

from tests.dobles import RelojFijo, RepositorioEnMemoria
from urgencia.aplicacion.consultar_alertas import ErrorConsultaAlertas, consultar_alertas
from urgencia.aplicacion.evaluacion_temporal import ejecutar_evaluacion_temporal
from urgencia.dominio.modelos import EpisodioPaciente, EstadoEpisodio, TiemposObjetivo


def test_should_filter_alerts_by_type_patient_time_range_and_limit() -> None:
    repo = RepositorioEnMemoria()
    t0 = datetime(2026, 12, 16, 7, 0)
    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id="PAC-104",
            episodio=1,
            estado=EstadoEpisodio.EN_COLA,
            categoria=4,
            llegada_en=t0,
            triage_en=t0,
            ultimo_evento_en=t0,
        )
    )
    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id="PAC-105",
            episodio=1,
            estado=EstadoEpisodio.EN_COLA,
            categoria=3,
            llegada_en=t0 + timedelta(hours=1),
            triage_en=t0 + timedelta(hours=1),
            ultimo_evento_en=t0 + timedelta(hours=1),
        )
    )

    reloj = RelojFijo(datetime(2026, 12, 16, 11, 5))
    ejecutar_evaluacion_temporal(repo, reloj, TiemposObjetivo())

    all_res = consultar_alertas(repo)
    assert all_res.total == 2
    assert len(all_res.alertas) == 2

    by_patient = consultar_alertas(repo, tipo="tiempo_excedido", paciente_id="PAC-104")
    assert by_patient.total == 1
    assert by_patient.alertas[0].paciente_id == "PAC-104"

    limited = consultar_alertas(repo, limit=1)
    assert limited.total == 2
    assert len(limited.alertas) == 1

    in_range = consultar_alertas(repo, desde="2026-12-16T11:00", hasta="2026-12-16T11:05")
    assert in_range.total == 2


def test_should_reject_invalid_filters_in_consultar_alertas() -> None:
    repo = RepositorioEnMemoria()

    with pytest.raises(ErrorConsultaAlertas) as exc_tipo:
        consultar_alertas(repo, tipo="desconocido")
    assert exc_tipo.value.codigo == "filtro_invalido"

    with pytest.raises(ErrorConsultaAlertas) as exc_limit:
        consultar_alertas(repo, limit=0)
    assert exc_limit.value.codigo == "filtro_invalido"

    with pytest.raises(ErrorConsultaAlertas) as exc_fecha:
        consultar_alertas(repo, desde="not-a-date")
    assert exc_fecha.value.codigo == "filtro_invalido"

    with pytest.raises(ErrorConsultaAlertas) as exc_rango:
        consultar_alertas(repo, desde="2026-12-16T12:00", hasta="2026-12-16T11:00")
    assert exc_rango.value.codigo == "filtro_invalido"
