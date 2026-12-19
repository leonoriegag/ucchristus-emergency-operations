"""Integration tests for restart-safe temporal evaluation in SQLite (HU-03)."""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from tests.dobles import RelojFijo
from urgencia.aplicacion.evaluacion_temporal import ejecutar_evaluacion_temporal
from urgencia.dominio.modelos import EpisodioPaciente, EstadoEpisodio, TiemposObjetivo
from urgencia.infraestructura.persistencia.bd import abrir_conexion, aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

TIEMPOS = TiemposObjetivo()  # C1:0, C2:10, C3:60, C4:120, C5:240


def _contar_filas(db_path: Path, tabla: str, filtro: str = "") -> int:
    with abrir_conexion(db_path) as conn:
        sql = f"SELECT COUNT(*) FROM {tabla}"
        if filtro:
            sql += f" WHERE {filtro}"
        row = conn.execute(sql).fetchone()
        assert row is not None
        return int(row[0])


def test_should_be_idempotent_across_service_restarts_and_preserve_domain_clock(
    tmp_path: Path,
) -> None:
    """Re-running temporal evaluation after a restart never duplicates alerts or escalations."""
    db_path = tmp_path / "urgencia_restart.db"
    aplicar_migraciones(db_path)

    t_triage = datetime(2026, 12, 16, 7, 0)
    reloj = RelojFijo(datetime(2026, 12, 16, 11, 5))

    repo1 = RepositorioSQLite(db_path)
    repo1.actualizar_reloj_dominio(t_triage)
    repo1.guardar_episodio(
        EpisodioPaciente(
            paciente_id="PAC-104",
            episodio=1,
            estado=EstadoEpisodio.EN_COLA,
            categoria=4,
            llegada_en=datetime(2026, 12, 16, 6, 55),
            triage_en=t_triage,
            triage_event_id="EV-TR-104",
            ultimo_evento_en=t_triage,
        )
    )

    # First evaluation cycle (wait = 245 min > 2 * 120)
    res1 = ejecutar_evaluacion_temporal(repo1, reloj, TIEMPOS)
    assert res1.alertas_excedido == 1
    assert res1.escalamientos == 1
    assert repo1.obtener_reloj_dominio() == t_triage

    # Simulate service restart: new RepositorioSQLite instance, advance clock 10 min
    reloj.avanzar(timedelta(minutes=10))
    repo2 = RepositorioSQLite(db_path)
    res2 = ejecutar_evaluacion_temporal(repo2, reloj, TIEMPOS)

    assert res2.alertas_excedido == 0
    assert res2.escalamientos == 0
    assert repo2.obtener_reloj_dominio() == t_triage
    assert _contar_filas(db_path, "alerta", "tipo = 'tiempo_excedido'") == 1
    assert _contar_filas(db_path, "cambio_estado", "tipo = 'escalamiento'") == 1

    ep = repo2.obtener_episodio("PAC-104")
    assert ep is not None
    assert ep.categoria == 4
    assert ep.escalada_a == 3


def test_should_not_emit_duplicate_alert_when_clave_dedup_already_exists(
    tmp_path: Path,
) -> None:
    """DB unique constraint on clave_dedup prevents duplicates even on direct insert race."""
    db_path = tmp_path / "urgencia_dedup.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)
    t_triage = datetime(2026, 12, 16, 8, 0)
    repo.guardar_episodio(
        EpisodioPaciente(
            paciente_id="PAC-200",
            episodio=1,
            estado=EstadoEpisodio.EN_COLA,
            categoria=3,
            llegada_en=t_triage,
            triage_en=t_triage,
            ultimo_evento_en=t_triage,
        )
    )

    reloj = RelojFijo(datetime(2026, 12, 16, 9, 1))
    res1 = ejecutar_evaluacion_temporal(repo, reloj, TIEMPOS)
    assert res1.alertas_excedido == 1

    # Verify DB-level constraint rejects raw duplicate clave_dedup
    with abrir_conexion(db_path) as conn:
        try:
            conn.execute(
                """
                INSERT INTO alerta (
                    tipo, emitida_en, desde_en, paciente_id, episodio, clave_dedup
                )
                VALUES (
                    'tiempo_excedido',
                    '2026-12-16T09:05',
                    '2026-12-16T09:00',
                    'PAC-200',
                    1,
                    'tiempo_excedido:PAC-200:1'
                )
                """
            )
            raised = False
        except sqlite3.IntegrityError:
            raised = True
        assert raised is True


def test_should_persist_saturation_alert_and_enforce_restart_safe_cooldown(
    tmp_path: Path,
) -> None:
    """Persist saturacion with NULL patient fields and enforce 60-min restart cooldown."""
    import json

    db_path = tmp_path / "urgencia_saturacion.db"
    aplicar_migraciones(db_path)

    t0 = datetime(2026, 12, 16, 7, 10)
    reloj = RelojFijo(datetime(2026, 12, 16, 7, 14))
    repo1 = RepositorioSQLite(db_path)

    for idx in range(1, 6):
        repo1.guardar_episodio(
            EpisodioPaciente(
                paciente_id=f"PAC-SAT-{idx}",
                episodio=1,
                estado=EstadoEpisodio.EN_COLA,
                categoria=3,
                llegada_en=t0,
                triage_en=t0 + timedelta(minutes=idx),
                ultimo_evento_en=t0 + timedelta(minutes=idx),
            )
        )

    res1 = ejecutar_evaluacion_temporal(repo1, reloj, TIEMPOS)
    assert res1.saturacion_emitida is True
    assert _contar_filas(db_path, "alerta", "tipo = 'saturacion'") == 1

    with abrir_conexion(db_path) as conn:
        row = conn.execute(
            """
            SELECT tipo, emitida_en, desde_en, paciente_id, episodio, clave_dedup, datos_json
            FROM alerta
            WHERE tipo = 'saturacion'
            """
        ).fetchone()
        assert row is not None
        assert row["emitida_en"] == "2026-12-16T07:14"
        assert row["desde_en"] == "2026-12-16T07:14"
        assert row["paciente_id"] is None
        assert row["episodio"] is None
        assert row["clave_dedup"] == "saturacion:2026-12-16T07:14"
        assert json.loads(row["datos_json"]) == {"cantidad_c3": 5, "umbral": 5}

    # Restart after 59 min -> suppressed
    reloj.avanzar(timedelta(minutes=59))
    repo2 = RepositorioSQLite(db_path)
    res2 = ejecutar_evaluacion_temporal(repo2, reloj, TIEMPOS)
    assert res2.saturacion_emitida is False
    assert _contar_filas(db_path, "alerta", "tipo = 'saturacion'") == 1

    # Advance +1 min (60 min total) -> emitted again
    reloj.avanzar(timedelta(minutes=1))
    res3 = ejecutar_evaluacion_temporal(repo2, reloj, TIEMPOS)
    assert res3.saturacion_emitida is True
    assert _contar_filas(db_path, "alerta", "tipo = 'saturacion'") == 2
