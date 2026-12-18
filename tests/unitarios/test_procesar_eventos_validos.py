"""Unit tests for valid event processing, re-entry, timestamps, and atomicity (HU-01-01)."""

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.dobles import RelojFijo, RepositorioEnMemoria
from urgencia.aplicacion.procesar_evento import procesar_evento_dict
from urgencia.dominio.modelos import (
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    MotivoRechazo,
    ResultadoRecepcion,
    TipoEvento,
)


def test_should_process_valid_lifecycle_events_and_advance_domain_clock() -> None:
    """Verify arrival -> triage -> inicio_atencion -> alta/hospitalizacion updates state & clock."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 23, 0, 0))

    r1 = procesar_evento_dict(
        {
            "event_id": "EV-1",
            "paciente_id": "PAC-1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:00",
        },
        repo,
        reloj,
    )
    r2 = procesar_evento_dict(
        {
            "event_id": "EV-2",
            "paciente_id": "PAC-1",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T10:05",
            "categoria": 3,
        },
        repo,
        reloj,
    )
    r3 = procesar_evento_dict(
        {
            "event_id": "EV-3",
            "paciente_id": "PAC-1",
            "tipo": "inicio_atencion",
            "fecha_hora": "2026-12-17T10:15",
            "box": "BOX-2",
        },
        repo,
        reloj,
    )
    r4 = procesar_evento_dict(
        {
            "event_id": "EV-4",
            "paciente_id": "PAC-1",
            "tipo": "alta",
            "fecha_hora": "2026-12-17T10:45",
        },
        repo,
        reloj,
    )

    assert [r.resultado for r in (r1, r2, r3, r4)] == [ResultadoRecepcion.ACEPTADO] * 4
    assert r4.estado is EstadoEpisodio.CERRADO
    ep = repo.obtener_episodio("PAC-1")
    assert ep is not None
    assert ep.episodio == 1
    assert ep.estado is EstadoEpisodio.CERRADO
    assert ep.categoria == 3
    assert ep.triage_en == datetime(2026, 12, 17, 10, 5)
    assert ep.triage_event_id == "EV-2"
    assert ep.atencion_en == datetime(2026, 12, 17, 10, 15)
    assert ep.box_evento == "BOX-2"
    assert ep.cierre_en == datetime(2026, 12, 17, 10, 45)
    assert ep.tipo_cierre is TipoEvento.ALTA
    assert ep.ultimo_evento_en == datetime(2026, 12, 17, 10, 45)
    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 17, 10, 45)
    assert len(repo._cambios) == 4


def test_should_allow_direct_closure_from_en_cola_to_cerrado() -> None:
    """Verify EN_COLA can transition directly to CERRADO via hospitalizacion."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 12, 0))

    procesar_evento_dict(
        {
            "event_id": "EV-1",
            "paciente_id": "PAC-2",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T09:00",
        },
        repo,
        reloj,
    )
    procesar_evento_dict(
        {
            "event_id": "EV-2",
            "paciente_id": "PAC-2",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T09:10",
            "categoria": 2,
        },
        repo,
        reloj,
    )
    res = procesar_evento_dict(
        {
            "event_id": "EV-3",
            "paciente_id": "PAC-2",
            "tipo": "hospitalizacion",
            "fecha_hora": "2026-12-17T09:20",
        },
        repo,
        reloj,
    )

    assert res.resultado is ResultadoRecepcion.ACEPTADO
    assert res.estado is EstadoEpisodio.CERRADO
    ep = repo.obtener_episodio("PAC-2")
    assert ep is not None
    assert ep.tipo_cierre is TipoEvento.HOSPITALIZACION
    assert ep.atencion_en is None


def test_should_reset_all_prior_episode_fields_on_patient_reentry() -> None:
    """Verify re-entry after CERRADO increments episodio and clears all episode-specific fields."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 15, 0))

    # Seed a closed episode with every field populated (including atencion_en, escalada_a, box)
    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id="PAC-RE",
            episodio=1,
            estado=EstadoEpisodio.CERRADO,
            categoria=4,
            llegada_en=datetime(2026, 12, 17, 8, 0),
            triage_en=datetime(2026, 12, 17, 8, 5),
            triage_event_id="EV-TRI-1",
            atencion_en=datetime(2026, 12, 17, 10, 0),
            box_evento="BOX-9",
            cierre_en=datetime(2026, 12, 17, 11, 0),
            tipo_cierre=TipoEvento.ALTA,
            escalada_a=3,
            ultimo_evento_en=datetime(2026, 12, 17, 11, 0),
            estado_box=EstadoBox.BOX_ASIGNADO,
            box="BOX-9",
        )
    )

    res = procesar_evento_dict(
        {
            "event_id": "EV-RE-1",
            "paciente_id": "PAC-RE",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T14:00",
        },
        repo,
        reloj,
    )

    assert res.resultado is ResultadoRecepcion.ACEPTADO
    assert res.episodio == 2
    assert res.estado is EstadoEpisodio.REGISTRADO

    ep = repo.obtener_episodio("PAC-RE")
    assert ep is not None
    assert ep.episodio == 2
    assert ep.estado is EstadoEpisodio.REGISTRADO
    assert ep.llegada_en == datetime(2026, 12, 17, 14, 0)
    assert ep.ultimo_evento_en == datetime(2026, 12, 17, 14, 0)
    assert ep.categoria is None
    assert ep.triage_en is None
    assert ep.triage_event_id is None
    assert ep.atencion_en is None
    assert ep.box_evento is None
    assert ep.cierre_en is None
    assert ep.tipo_cierre is None
    assert ep.escalada_a is None
    assert ep.estado_box is EstadoBox.SIN_ASIGNAR
    assert ep.box is None


def test_should_accept_equal_timestamp_and_isolate_operational_clock() -> None:
    """Verify boundary timestamp == ultimo_evento_en and separation from Reloj.ahora()."""
    repo = RepositorioEnMemoria()
    operational_now = datetime(2026, 12, 17, 23, 59, 59)
    reloj = RelojFijo(operational_now)

    # Patient A advances global reloj_de_dominio to 12:00
    procesar_evento_dict(
        {
            "event_id": "EV-A1",
            "paciente_id": "PAC-A",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T12:00",
        },
        repo,
        reloj,
    )
    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 17, 12, 0)

    # Patient B arrives with earlier fecha_hora (11:00 < 12:00 global clock)
    r_b1 = procesar_evento_dict(
        {
            "event_id": "EV-B1",
            "paciente_id": "PAC-B",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T11:00",
        },
        repo,
        reloj,
    )
    # Patient B receives triage at the exact same timestamp (11:00 == ultimo_evento_en)
    r_b2 = procesar_evento_dict(
        {
            "event_id": "EV-B2",
            "paciente_id": "PAC-B",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T11:00",
            "categoria": 3,
        },
        repo,
        reloj,
    )

    assert r_b1.resultado is ResultadoRecepcion.ACEPTADO
    assert r_b2.resultado is ResultadoRecepcion.ACEPTADO
    assert r_b2.estado is EstadoEpisodio.EN_COLA

    # Global domain clock must remain at 12:00 (not overwritten by 11:00 or operational_now)
    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 17, 12, 0)
    ep_b = repo.obtener_episodio("PAC-B")
    assert ep_b is not None
    assert ep_b.ultimo_evento_en == datetime(2026, 12, 17, 11, 0)
    # Operational metadata uses Reloj.ahora()
    assert repo._eventos_recibidos[-1].recibido_en == operational_now


def test_should_leave_no_partial_domain_mutation_when_transaction_fails() -> None:
    """Verify domain failure inside transaction leaves episodio, cambios, and clock untouched."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0))

    with patch.object(
        repo,
        "actualizar_reloj_dominio",
        side_effect=RuntimeError("simulated failure"),
    ):
        with pytest.raises(RuntimeError, match="simulated failure"):
            procesar_evento_dict(
                {
                    "event_id": "EV-ERR",
                    "paciente_id": "PAC-ERR",
                    "tipo": "llegada",
                    "fecha_hora": "2026-12-17T10:00",
                },
                repo,
                reloj,
            )

    assert repo.obtener_episodio("PAC-ERR") is None
    assert len(repo._cambios) == 0
    assert repo.obtener_reloj_dominio() is None
    assert repo._eventos_recibidos[-1].motivo_codigo is MotivoRechazo.ERROR_PROCESAMIENTO


def test_should_resolve_integrity_conflict_race_on_invalid_payload_as_duplicado(
    tmp_path: Path,
) -> None:
    """Verify ConflictoIntegridadError on PAYLOAD_INVALIDO race resolves to duplicado."""
    from urgencia.aplicacion.procesar_evento import procesar_evento_crudo
    from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
    from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

    db_path = tmp_path / "urgencia_race_invalid.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 5, 0))
    raw = b'{"event_id":"EV-BAD-RACE","paciente_id":"PAC-BAD","tipo":"desconocido"}'

    r1 = procesar_evento_crudo(raw, repo, reloj)
    assert r1.resultado is ResultadoRecepcion.RECHAZADO

    real_obtener = repo.obtener_evento_original
    calls = 0

    def _stale_once(event_id: str):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        return None if calls == 1 else real_obtener(event_id)

    with patch.object(repo, "obtener_evento_original", side_effect=_stale_once):
        r2 = procesar_evento_crudo(raw, repo, reloj)

    assert r2.resultado is ResultadoRecepcion.DUPLICADO
