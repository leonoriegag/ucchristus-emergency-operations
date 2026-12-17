"""Integration tests for RT-02 SQLite persistence, WAL mode, constraints, and migrations."""

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import (
    abrir_conexion,
    aplicar_migraciones,
    obtener_version_esquema,
    transaccion_escritura,
)


def _insert_paciente(conn: sqlite3.Connection, paciente_id: str = "PAC-1") -> None:
    """Insert a minimal valid row into paciente for FK-dependent constraint tests."""
    conn.execute(
        """
        INSERT INTO paciente (
            paciente_id, episodio, estado, llegada_en, ultimo_evento_en, estado_box
        ) VALUES (?, 1, 'REGISTRADO', '2026-12-17T10:00', '2026-12-17T10:00', 'SIN_ASIGNAR')
        """,
        (paciente_id,),
    )


def test_should_create_schema_from_scratch_with_wal_and_pragmas(tmp_path: Path) -> None:
    """Verify fresh DB creation, parent dir creation, WAL mode, foreign keys, and user_version."""
    # Arrange
    db_path = tmp_path / "nested" / "urgencia.db"

    # Act
    version = aplicar_migraciones(db_path)

    # Assert
    assert db_path.is_file()
    assert version == 1
    assert obtener_version_esquema(db_path) == 1

    with abrir_conexion(db_path) as conn:
        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        foreign_keys = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        busy_timeout = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
            ).fetchall()
        }
        sistema_row = conn.execute("SELECT id, reloj_de_dominio FROM sistema;").fetchone()

    assert str(journal_mode).lower() == "wal"
    assert foreign_keys == 1
    assert busy_timeout == 5000
    assert tables == {
        "paciente",
        "evento_recibido",
        "cambio_estado",
        "alerta",
        "asignacion_box",
        "intento_asignacion",
        "sistema",
    }
    assert tuple(sistema_row) == (1, None)


def test_should_be_idempotent_when_migrations_run_twice(tmp_path: Path) -> None:
    """Verify re-running migrations on an up-to-date DB preserves data and user_version."""
    # Arrange
    db_path = tmp_path / "urgencia.db"
    aplicar_migraciones(db_path)
    with abrir_conexion(db_path) as conn:
        with transaccion_escritura(conn):
            _insert_paciente(conn, "PAC-KEEP")

    # Act
    version_second = aplicar_migraciones(db_path)

    # Assert
    assert version_second == 1
    with abrir_conexion(db_path) as conn:
        row = conn.execute(
            "SELECT paciente_id FROM paciente WHERE paciente_id = 'PAC-KEEP';"
        ).fetchone()
    assert row is not None
    assert row[0] == "PAC-KEEP"


def test_should_fail_fast_when_database_file_is_corrupt(tmp_path: Path) -> None:
    """Verify non-SQLite/corrupt file raises DatabaseError instead of overwriting."""
    # Arrange
    db_path = tmp_path / "corrupt.db"
    db_path.write_bytes(b"not a valid sqlite file")

    # Act & Assert
    with pytest.raises(sqlite3.DatabaseError):
        aplicar_migraciones(db_path)


def test_should_enforce_partial_unique_index_and_allow_rejected_unknown_patient(
    tmp_path: Path,
) -> None:
    """Verify evento_recibido partial unique index and unconstrained paciente_id auditing."""
    # Arrange
    db_path = tmp_path / "urgencia.db"
    aplicar_migraciones(db_path)

    with abrir_conexion(db_path) as conn:
        with transaccion_escritura(conn):
            conn.execute(
                """
                INSERT INTO evento_recibido (
                    event_id, paciente_id, payload_json, payload_hash,
                    resultado, motivo_codigo, recibido_en
                ) VALUES (
                    'EV-1', 'PAC-UNKNOWN', '{}', 'hash-1',
                    'rechazado', 'paciente_desconocido', '2026-12-17T10:00:00'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO evento_recibido (
                    event_id, paciente_id, payload_json, payload_hash,
                    resultado, motivo_codigo, recibido_en
                ) VALUES (
                    'EV-1', 'PAC-UNKNOWN', '{}', 'hash-1',
                    'duplicado', NULL, '2026-12-17T10:00:01'
                )
                """
            )

        # Act & Assert: second non-duplicate with same event_id violates partial unique index
        with pytest.raises(sqlite3.IntegrityError):
            with transaccion_escritura(conn):
                conn.execute(
                    """
                    INSERT INTO evento_recibido (
                        event_id, paciente_id, payload_json, payload_hash,
                        resultado, motivo_codigo, recibido_en
                    ) VALUES (
                        'EV-1', NULL, 'bad-json', 'hash-2',
                        'rechazado', 'payload_invalido', '2026-12-17T10:00:02'
                    )
                    """
                )


def test_should_enforce_foreign_keys_and_unique_constraints(tmp_path: Path) -> None:
    """Verify FK checks and unique constraints on alerta and asignacion_box."""
    # Arrange
    db_path = tmp_path / "urgencia.db"
    aplicar_migraciones(db_path)

    with abrir_conexion(db_path) as conn:
        # Act & Assert: FK violation on cambio_estado without paciente
        with pytest.raises(sqlite3.IntegrityError):
            with transaccion_escritura(conn):
                conn.execute(
                    """
                    INSERT INTO cambio_estado (
                        paciente_id, episodio, tipo, desde, hasta,
                        ocurrido_en, registrado_en, causa_tipo, causa_id
                    ) VALUES (
                        'MISSING', 1, 'transicion', NULL, 'REGISTRADO',
                        '2026-12-17T10:00', '2026-12-17T10:00', 'evento', 'EV-1'
                    )
                    """
                )

        # Arrange valid patient
        with transaccion_escritura(conn):
            _insert_paciente(conn, "PAC-1")
            conn.execute(
                """
                INSERT INTO alerta (
                    tipo, emitida_en, desde_en, paciente_id, episodio, clave_dedup
                ) VALUES (
                    'tiempo_excedido', '2026-12-17T10:20', '2026-12-17T10:20',
                    'PAC-1', 1, 'tiempo_excedido:PAC-1:1'
                )
                """
            )
            conn.execute(
                """
                INSERT INTO asignacion_box (
                    clave, paciente_id, episodio, estado
                ) VALUES ('box:PAC-1:EV-T1', 'PAC-1', 1, 'EN_CURSO')
                """
            )

        # Act & Assert: duplicate alerta.clave_dedup
        with pytest.raises(sqlite3.IntegrityError):
            with transaccion_escritura(conn):
                conn.execute(
                    """
                    INSERT INTO alerta (
                        tipo, emitida_en, desde_en, paciente_id, episodio, clave_dedup
                    ) VALUES (
                        'tiempo_excedido', '2026-12-17T10:25', '2026-12-17T10:20',
                        'PAC-1', 1, 'tiempo_excedido:PAC-1:1'
                    )
                    """
                )

        # Act & Assert: duplicate asignacion_box(paciente_id, episodio)
        with pytest.raises(sqlite3.IntegrityError):
            with transaccion_escritura(conn):
                conn.execute(
                    """
                    INSERT INTO asignacion_box (
                        clave, paciente_id, episodio, estado
                    ) VALUES ('box:PAC-1:EV-T2', 'PAC-1', 1, 'EN_CURSO')
                    """
                )


def test_should_rollback_all_writes_when_transaction_raises(tmp_path: Path) -> None:
    """Verify transaccion_escritura rolls back all prior writes if an exception occurs."""
    # Arrange
    db_path = tmp_path / "urgencia.db"
    aplicar_migraciones(db_path)

    with abrir_conexion(db_path) as conn:
        # Act
        with pytest.raises(RuntimeError, match="boom"):
            with transaccion_escritura(conn):
                _insert_paciente(conn, "PAC-ROLLBACK")
                raise RuntimeError("boom")

        # Assert
        count = conn.execute(
            "SELECT COUNT(*) FROM paciente WHERE paciente_id = 'PAC-ROLLBACK';"
        ).fetchone()[0]
        assert count == 0


def test_should_report_live_schema_version_on_salud_endpoint(tmp_path: Path) -> None:
    """Verify create_app runs migrations and GET /salud reports version_esquema == 1."""
    # Arrange
    db_path = tmp_path / "salud.db"
    app = create_app(UrgenciaConfig(_env_file=None, URGENCIA_BD=db_path))
    client = TestClient(app)

    # Act
    response = client.get("/salud")

    # Assert
    assert response.status_code == 200
    assert response.json() == {
        "estado": "ok",
        "version_esquema": 1,
        "ultimo_contacto_camas": None,
    }
