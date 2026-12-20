"""Integration tests for evento_recibido migration 002 and RepositorioSQLite audit methods."""

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from urgencia.dominio.modelos import (
    EventoRecibidoRegistro,
    MotivoRechazo,
    ResultadoRecepcion,
    TipoEvento,
)
from urgencia.infraestructura.persistencia.bd import (
    abrir_conexion,
    aplicar_migraciones,
    obtener_version_esquema,
    transaccion_escritura,
)
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite


def test_should_allow_duplicado_and_duplicado_inconsistente_while_blocking_second_aceptado(
    tmp_path: Path,
) -> None:
    """Verify migration 002 refines partial unique index on evento_recibido(event_id)."""
    db_path = tmp_path / "urgencia.db"
    version = aplicar_migraciones(db_path)
    assert version >= 2
    assert obtener_version_esquema(db_path) == version

    with abrir_conexion(db_path) as conn:
        with transaccion_escritura(conn):
            conn.execute(
                """
                INSERT INTO evento_recibido (
                    event_id, paciente_id, payload_json, payload_hash,
                    resultado, motivo_codigo, recibido_en
                ) VALUES (
                    'EV-100', 'PAC-1', '{"a":1}', 'hash-1',
                    'aceptado', NULL, '2026-12-17T10:00:00'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO evento_recibido (
                    event_id, paciente_id, payload_json, payload_hash,
                    resultado, motivo_codigo, recibido_en
                ) VALUES (
                    'EV-100', 'PAC-1', '{"a":1}', 'hash-1',
                    'duplicado', NULL, '2026-12-17T10:00:01'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO evento_recibido (
                    event_id, paciente_id, payload_json, payload_hash,
                    resultado, motivo_codigo, recibido_en
                ) VALUES (
                    'EV-100', 'PAC-1', '{"a":2}', 'hash-2',
                    'rechazado', 'duplicado_inconsistente', '2026-12-17T10:00:02'
                )
                """
            )

        with pytest.raises(sqlite3.IntegrityError):
            with transaccion_escritura(conn):
                conn.execute(
                    """
                    INSERT INTO evento_recibido (
                        event_id, paciente_id, payload_json, payload_hash,
                        resultado, motivo_codigo, recibido_en
                    ) VALUES (
                        'EV-100', 'PAC-1', '{"a":1}', 'hash-1',
                        'aceptado', NULL, '2026-12-17T10:00:03'
                    )
                    """
                )


def test_should_persist_and_fetch_original_evento_recibido_append_only(tmp_path: Path) -> None:
    """Verify RepositorioSQLite.registrar_evento_recibido and obtener_evento_original."""
    db_path = tmp_path / "urgencia.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)

    original = EventoRecibidoRegistro(
        event_id="EV-200",
        paciente_id="PAC-200",
        episodio=1,
        tipo=TipoEvento.LLEGADA,
        fecha_hora=datetime(2026, 12, 17, 10, 0),
        categoria=None,
        box=None,
        payload_json='{"event_id":"EV-200"}',
        payload_hash="sha256-orig",
        resultado=ResultadoRecepcion.ACEPTADO,
        motivo_codigo=None,
        recibido_en=datetime(2026, 12, 17, 10, 0, 5),
    )
    inconsistente = EventoRecibidoRegistro(
        event_id="EV-200",
        paciente_id="PAC-200",
        episodio=None,
        tipo=TipoEvento.LLEGADA,
        fecha_hora=datetime(2026, 12, 17, 10, 1),
        categoria=None,
        box=None,
        payload_json='{"event_id":"EV-200","extra":1}',
        payload_hash="sha256-diff",
        resultado=ResultadoRecepcion.RECHAZADO,
        motivo_codigo=MotivoRechazo.DUPLICADO_INCONSISTENTE,
        recibido_en=datetime(2026, 12, 17, 10, 1, 0),
    )

    repo.registrar_evento_recibido(original)
    repo.registrar_evento_recibido(inconsistente)

    fetched = repo.obtener_evento_original("EV-200")
    assert fetched is not None
    assert fetched.event_id == "EV-200"
    assert fetched.payload_hash == "sha256-orig"
    assert fetched.resultado is ResultadoRecepcion.ACEPTADO
    assert repo.obtener_evento_original("EV-NONEXISTENT") is None
