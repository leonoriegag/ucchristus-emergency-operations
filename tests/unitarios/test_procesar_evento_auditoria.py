"""Unit and integration tests for event reception auditing and transaction boundaries."""

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.dobles import RelojFijo, RepositorioEnMemoria
from urgencia.aplicacion.procesar_evento import procesar_evento_crudo
from urgencia.dominio.modelos import (
    MotivoRechazo,
    ResultadoRecepcion,
)
from urgencia.infraestructura.persistencia.bd import abrir_conexion, aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite


def test_should_audit_accepted_event_and_update_episode() -> None:
    """Verify valid event commits both episode state and aceptado audit row."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0, 5))
    raw = (
        b'{"event_id":"EV-1","paciente_id":"PAC-1","tipo":"llegada",'
        b'"fecha_hora":"2026-12-17T10:00"}'
    )

    res = procesar_evento_crudo(raw, repo, reloj)

    assert res.resultado is ResultadoRecepcion.ACEPTADO
    assert res.episodio == 1
    assert len(repo._eventos_recibidos) == 1
    audit = repo._eventos_recibidos[0]
    assert audit.event_id == "EV-1"
    assert audit.resultado is ResultadoRecepcion.ACEPTADO
    assert audit.motivo_codigo is None
    assert repo.obtener_episodio("PAC-1") is not None


def test_should_audit_domain_rejection_without_mutating_episode() -> None:
    """Verify domain rejection records rechazado without creating or mutating episode."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 1, 0))
    raw = (
        b'{"event_id":"EV-2","paciente_id":"PAC-UNKNOWN","tipo":"triage",'
        b'"fecha_hora":"2026-12-17T10:01","categoria":2}'
    )

    res = procesar_evento_crudo(raw, repo, reloj)

    assert res.resultado is ResultadoRecepcion.RECHAZADO
    assert res.motivo_codigo is MotivoRechazo.PACIENTE_DESCONOCIDO
    assert repo.obtener_episodio("PAC-UNKNOWN") is None
    assert len(repo._eventos_recibidos) == 1
    assert repo._eventos_recibidos[0].resultado is ResultadoRecepcion.RECHAZADO
    assert repo._eventos_recibidos[0].motivo_codigo is MotivoRechazo.PACIENTE_DESCONOCIDO


def test_should_audit_identical_duplicate_and_inconsistent_duplicate_without_overwriting() -> None:
    """Verify repeated event_id appends duplicado or duplicado_inconsistente rows."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0, 0))
    raw_orig = (
        b'{"event_id":"EV-3","paciente_id":"PAC-3","tipo":"llegada","fecha_hora":"2026-12-17T10:00"}'
    )
    raw_reordered = (
        b'{"fecha_hora":"2026-12-17T10:00","tipo":"llegada","paciente_id":"PAC-3","event_id":"EV-3"}'
    )
    raw_conflict = (
        b'{"event_id":"EV-3","paciente_id":"PAC-3","tipo":"llegada","fecha_hora":"2026-12-17T10:05"}'
    )

    r1 = procesar_evento_crudo(raw_orig, repo, reloj)
    r2 = procesar_evento_crudo(raw_reordered, repo, reloj)
    r3 = procesar_evento_crudo(raw_conflict, repo, reloj)

    assert r1.resultado is ResultadoRecepcion.ACEPTADO
    assert r2.resultado is ResultadoRecepcion.DUPLICADO
    assert r3.resultado is ResultadoRecepcion.RECHAZADO
    assert r3.motivo_codigo is MotivoRechazo.DUPLICADO_INCONSISTENTE
    assert len(repo._eventos_recibidos) == 3
    assert repo._eventos_recibidos[0].resultado is ResultadoRecepcion.ACEPTADO
    assert repo._eventos_recibidos[1].resultado is ResultadoRecepcion.DUPLICADO
    assert repo._eventos_recibidos[2].motivo_codigo is MotivoRechazo.DUPLICADO_INCONSISTENTE


def test_should_audit_unparseable_and_missing_id_payloads_with_synthetic_event_id() -> None:
    """Verify malformed JSON and missing identifiers are persisted with INVALID: prefix."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 2, 0))

    r_bad_json = procesar_evento_crudo(b"{not-valid-json", repo, reloj)
    r_missing_id = procesar_evento_crudo(b'{"paciente_id":"PAC-4","tipo":"llegada"}', repo, reloj)

    assert r_bad_json.resultado is ResultadoRecepcion.RECHAZADO
    assert r_bad_json.motivo_codigo is MotivoRechazo.PAYLOAD_INVALIDO
    assert r_bad_json.es_error_formato is True
    assert r_bad_json.event_id.startswith("INVALID:")

    assert r_missing_id.resultado is ResultadoRecepcion.RECHAZADO
    assert r_missing_id.motivo_codigo is MotivoRechazo.PAYLOAD_INVALIDO
    assert r_missing_id.es_error_formato is True
    assert r_missing_id.event_id.startswith("INVALID:")
    assert len(repo._eventos_recibidos) == 2


def test_should_preserve_audit_row_when_domain_transaction_fails_mid_flight(
    tmp_path: Path,
) -> None:
    """Verify mid-transaction exception rolls back paciente while persisting audit row."""
    db_path = tmp_path / "urgencia.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 3, 0))
    raw = (
        b'{"event_id":"EV-FAIL","paciente_id":"PAC-FAIL",'
        b'"tipo":"llegada","fecha_hora":"2026-12-17T10:03"}'
    )

    with patch.object(
        RepositorioSQLite,
        "actualizar_reloj_dominio",
        side_effect=RuntimeError("simulated mid-tx failure"),
    ):
        with pytest.raises(RuntimeError, match="simulated mid-tx failure"):
            procesar_evento_crudo(raw, repo, reloj)

    assert repo.obtener_episodio("PAC-FAIL") is None
    with abrir_conexion(db_path) as conn:
        rows = conn.execute(
            "SELECT event_id, resultado, motivo_codigo FROM evento_recibido "
            "WHERE event_id = 'EV-FAIL';"
        ).fetchall()
    assert len(rows) == 1
    assert tuple(rows[0]) == ("EV-FAIL", "rechazado", "error_procesamiento")


def test_should_resolve_concurrent_integrity_error_race_as_duplicado(tmp_path: Path) -> None:
    """Verify IntegrityError on concurrent event_id insert resolves to duplicado."""
    db_path = tmp_path / "urgencia.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 4, 0))
    raw = (
        b'{"event_id":"EV-RACE","paciente_id":"PAC-RACE",'
        b'"tipo":"llegada","fecha_hora":"2026-12-17T10:04"}'
    )

    # First request succeeds
    r1 = procesar_evento_crudo(raw, repo, reloj)
    assert r1.resultado is ResultadoRecepcion.ACEPTADO

    # Simulate race where initial pre-check missed the row, hitting IntegrityError on insert
    real_obtener = repo.obtener_evento_original
    call_count = 0

    def _stale_first_lookup(event_id: str):  # type: ignore[no-untyped-def]
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return None
        return real_obtener(event_id)

    with patch.object(repo, "obtener_evento_original", side_effect=_stale_first_lookup):
        r2 = procesar_evento_crudo(raw, repo, reloj)

    assert r2.resultado is ResultadoRecepcion.DUPLICADO
    with abrir_conexion(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM evento_recibido WHERE event_id = 'EV-RACE';"
        ).fetchone()[0]
    assert count == 2


def test_should_not_mutate_domain_state_clock_or_alerts_on_duplicate_or_inconsistent_events() -> (
    None
):
    """Verify duplicado and duplicado_inconsistente produce zero domain side effects."""
    repo = RepositorioEnMemoria()
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0, 0))

    llegada = (
        b'{"event_id":"EV-SIDE-1","paciente_id":"PAC-SIDE",'
        b'"tipo":"llegada","fecha_hora":"2026-12-17T10:00"}'
    )
    triage = (
        b'{"event_id":"EV-SIDE-2","paciente_id":"PAC-SIDE",'
        b'"tipo":"triage","fecha_hora":"2026-12-17T10:05","categoria":3}'
    )
    triage_reordered = (
        b'{"categoria":3,"fecha_hora":"2026-12-17T10:05",'
        b'"tipo":"triage","paciente_id":"PAC-SIDE","event_id":"EV-SIDE-2"}'
    )
    triage_conflict = (
        b'{"event_id":"EV-SIDE-2","paciente_id":"PAC-SIDE",'
        b'"tipo":"triage","fecha_hora":"2026-12-17T10:10","categoria":2}'
    )

    assert procesar_evento_crudo(llegada, repo, reloj).resultado is ResultadoRecepcion.ACEPTADO
    assert procesar_evento_crudo(triage, repo, reloj).resultado is ResultadoRecepcion.ACEPTADO

    episodio_antes = repo.obtener_episodio("PAC-SIDE")
    cambios_antes = len(repo._cambios)
    alertas_antes = len(repo._alertas)
    reloj_antes = repo.obtener_reloj_dominio()

    res_dup = procesar_evento_crudo(triage_reordered, repo, reloj)
    res_inc = procesar_evento_crudo(triage_conflict, repo, reloj)

    assert res_dup.resultado is ResultadoRecepcion.DUPLICADO
    assert res_inc.resultado is ResultadoRecepcion.RECHAZADO
    assert res_inc.motivo_codigo is MotivoRechazo.DUPLICADO_INCONSISTENTE
    assert repo.obtener_episodio("PAC-SIDE") == episodio_antes
    assert len(repo._cambios) == cambios_antes
    assert len(repo._alertas) == alertas_antes
    assert repo.obtener_reloj_dominio() == reloj_antes
    assert len(repo._eventos_recibidos) == 4
