"""SQLite and HTTP integration tests for valid event processing (HU-01-01)."""

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.aplicacion.procesar_evento import procesar_evento_dict
from urgencia.config import UrgenciaConfig
from urgencia.dominio.modelos import ResultadoRecepcion
from urgencia.infraestructura.persistencia.bd import abrir_conexion, aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite


def _make_client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "urgencia_valid.db"
    config = UrgenciaConfig(URGENCIA_BD=db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 22, 0, 0))
    app = create_app(config=config, reloj=reloj)
    return TestClient(app), db_path


def test_should_persist_full_lifecycle_and_clear_columns_on_sqlite_reentry(
    tmp_path: Path,
) -> None:
    """Verify SQLite persists lifecycle across all 4 tables and clears columns on re-entry."""
    db_path = tmp_path / "urgencia_lifecycle.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 20, 0, 0))

    events = [
        {
            "event_id": "E1",
            "paciente_id": "P-100",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T09:00",
        },
        {
            "event_id": "E2",
            "paciente_id": "P-100",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T09:10",
            "categoria": 3,
        },
        {
            "event_id": "E3",
            "paciente_id": "P-100",
            "tipo": "inicio_atencion",
            "fecha_hora": "2026-12-17T09:20",
            "box": "BOX-5",
        },
        {
            "event_id": "E4",
            "paciente_id": "P-100",
            "tipo": "alta",
            "fecha_hora": "2026-12-17T09:50",
        },
    ]
    for ev in events:
        res = procesar_evento_dict(ev, repo, reloj)
        assert res.resultado is ResultadoRecepcion.ACEPTADO

    # Simulate prior episode having escalada_a and box populated before re-entry
    with abrir_conexion(db_path) as conn:
        conn.execute(
            "UPDATE paciente SET escalada_a = 2, estado_box = 'BOX_ASIGNADO', box = 'BOX-5' "
            "WHERE paciente_id = 'P-100';"
        )
        conn.commit()

    reentry = procesar_evento_dict(
        {
            "event_id": "E5",
            "paciente_id": "P-100",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T12:00",
        },
        repo,
        reloj,
    )
    assert reentry.resultado is ResultadoRecepcion.ACEPTADO
    assert reentry.episodio == 2

    with abrir_conexion(db_path) as conn:
        pac = conn.execute(
            """
            SELECT episodio, estado, categoria, llegada_en, triage_en, triage_event_id,
                   atencion_en, box_evento, cierre_en, tipo_cierre, escalada_a,
                   ultimo_evento_en, estado_box, box
            FROM paciente WHERE paciente_id = 'P-100';
            """
        ).fetchone()
        cambios_count = conn.execute(
            "SELECT COUNT(*) FROM cambio_estado WHERE paciente_id = 'P-100';"
        ).fetchone()[0]
        recibidos_count = conn.execute(
            "SELECT COUNT(*) FROM evento_recibido "
            "WHERE paciente_id = 'P-100' AND resultado = 'aceptado';"
        ).fetchone()[0]
        reloj_dom = conn.execute(
            "SELECT reloj_de_dominio FROM sistema WHERE id = 1;"
        ).fetchone()[0]

    assert tuple(pac) == (
        2,
        "REGISTRADO",
        None,
        "2026-12-17T12:00",
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        "2026-12-17T12:00",
        "SIN_ASIGNAR",
        None,
    )
    assert cambios_count == 5
    assert recibidos_count == 5
    assert reloj_dom == "2026-12-17T12:00"


def test_should_rollback_paciente_cambio_and_clock_on_mid_transaction_error(
    tmp_path: Path,
) -> None:
    """Verify SQLite rolls back paciente, cambio_estado, and clock while auditing failure."""
    db_path = tmp_path / "urgencia_rollback.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 20, 0, 0))

    # Establish initial valid state
    procesar_evento_dict(
        {
            "event_id": "EV-INIT",
            "paciente_id": "PAC-RB",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:00",
        },
        repo,
        reloj,
    )

    # Fail after guardar_episodio (during actualizar_reloj_dominio) on triage
    with patch.object(
        RepositorioSQLite,
        "actualizar_reloj_dominio",
        side_effect=RuntimeError("db failure after guardar_episodio"),
    ):
        with pytest.raises(RuntimeError, match="db failure after guardar_episodio"):
            procesar_evento_dict(
                {
                    "event_id": "EV-FAIL-TRIAGE",
                    "paciente_id": "PAC-RB",
                    "tipo": "triage",
                    "fecha_hora": "2026-12-17T10:15",
                    "categoria": 2,
                },
                repo,
                reloj,
            )

    with abrir_conexion(db_path) as conn:
        pac = conn.execute(
            "SELECT estado, categoria, ultimo_evento_en FROM paciente WHERE paciente_id = 'PAC-RB';"
        ).fetchone()
        cambios = conn.execute(
            "SELECT COUNT(*) FROM cambio_estado WHERE paciente_id = 'PAC-RB';"
        ).fetchone()[0]
        reloj_dom = conn.execute(
            "SELECT reloj_de_dominio FROM sistema WHERE id = 1;"
        ).fetchone()[0]
        audit = conn.execute(
            "SELECT resultado, motivo_codigo FROM evento_recibido "
            "WHERE event_id = 'EV-FAIL-TRIAGE';"
        ).fetchone()

    assert tuple(pac) == ("REGISTRADO", None, "2026-12-17T10:00")
    assert cambios == 1
    assert reloj_dom == "2026-12-17T10:00"
    assert tuple(audit) == ("rechazado", "error_procesamiento")


def test_should_process_valid_events_and_boundary_timestamps_via_http_endpoints(
    tmp_path: Path,
) -> None:
    """Verify POST /eventos (201) and POST /eventos/lote (200) for valid & boundary events."""
    client, db_path = _make_client(tmp_path)

    r_llegada = client.post(
        "/eventos",
        json={
            "event_id": "HTTP-1",
            "paciente_id": "PAC-H1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:00",
        },
    )
    assert r_llegada.status_code == 201
    assert r_llegada.json() == {
        "resultado": "aceptado",
        "event_id": "HTTP-1",
        "paciente_id": "PAC-H1",
        "episodio": 1,
        "estado": "REGISTRADO",
        "alertas_generadas": [],
    }

    # Batch with equal-timestamp triage, inicio_atencion, alta, re-entry, and earlier-clock patient
    r_lote = client.post(
        "/eventos/lote",
        json={
            "eventos": [
                {
                    "event_id": "HTTP-2",
                    "paciente_id": "PAC-H1",
                    "tipo": "triage",
                    "fecha_hora": "2026-12-17T10:00",
                    "categoria": 3,
                },
                {
                    "event_id": "HTTP-3",
                    "paciente_id": "PAC-H1",
                    "tipo": "inicio_atencion",
                    "fecha_hora": "2026-12-17T10:20",
                    "box": "BOX-1",
                },
                {
                    "event_id": "HTTP-4",
                    "paciente_id": "PAC-H1",
                    "tipo": "alta",
                    "fecha_hora": "2026-12-17T10:50",
                },
                {
                    "event_id": "HTTP-5",
                    "paciente_id": "PAC-H1",
                    "tipo": "llegada",
                    "fecha_hora": "2026-12-17T11:30",
                },
                {
                    "event_id": "HTTP-6",
                    "paciente_id": "PAC-H2",
                    "tipo": "llegada",
                    "fecha_hora": "2026-12-17T09:30",
                },
            ]
        },
    )
    assert r_lote.status_code == 200
    assert r_lote.json() == {
        "recibidos": 5,
        "aceptados": 5,
        "duplicados": 0,
        "rechazados": [],
        "alertas_generadas": 0,
    }

    with abrir_conexion(db_path) as conn:
        h1_ep = conn.execute(
            "SELECT episodio, estado FROM paciente WHERE paciente_id = 'PAC-H1';"
        ).fetchone()
        reloj_dom = conn.execute(
            "SELECT reloj_de_dominio FROM sistema WHERE id = 1;"
        ).fetchone()[0]
    assert tuple(h1_ep) == (2, "REGISTRADO")
    assert reloj_dom == "2026-12-17T11:30"
