"""Integration tests for RepositorioSQLite and RelojSistema."""

from datetime import datetime
from pathlib import Path

import pytest

from urgencia.dominio.puertos import Reloj, Repositorio
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite
from urgencia.infraestructura.reloj import RelojSistema


def test_should_persist_and_rollback_domain_clock_in_sqlite(tmp_path: Path) -> None:
    """Verify RepositorioSQLite satisfies Repositorio and rolls back failed transactions."""
    db_path = tmp_path / "urgencia_repo.db"
    aplicar_migraciones(db_path)

    repo = RepositorioSQLite(db_path)
    assert isinstance(repo, Repositorio)
    assert repo.obtener_reloj_dominio() is None

    ts = datetime(2026, 12, 17, 11, 5)
    repo.ejecutar_en_transaccion(lambda tx: tx.actualizar_reloj_dominio(ts))
    assert repo.obtener_reloj_dominio() == ts

    with pytest.raises(RuntimeError, match="abort"):
        def _fail(tx: Repositorio) -> None:
            tx.actualizar_reloj_dominio(datetime(2026, 12, 17, 12, 0))
            raise RuntimeError("abort")

        repo.ejecutar_en_transaccion(_fail)

    assert repo.obtener_reloj_dominio() == ts


def test_should_return_naive_local_datetime_from_reloj_sistema() -> None:
    """Verify RelojSistema implements Reloj and returns a naive datetime."""
    reloj = RelojSistema()
    assert isinstance(reloj, Reloj)
    now = reloj.ahora()
    assert isinstance(now, datetime)
    assert now.tzinfo is None


def test_should_persist_temporal_evaluation_idempotently_and_keep_domain_clock_monotonic(
    tmp_path: Path,
) -> None:
    """Verify SQLite temporal evaluation persistence, dedup, and monotonic domain clock."""
    from datetime import timedelta

    from tests.dobles import RelojFijo
    from urgencia.aplicacion.evaluacion_temporal import ejecutar_evaluacion_temporal
    from urgencia.dominio.modelos import TiemposObjetivo
    from urgencia.infraestructura.persistencia.bd import abrir_conexion

    db_path = tmp_path / "urgencia_temporal.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)

    # Monotonic domain clock
    repo.ejecutar_en_transaccion(
        lambda tx: tx.actualizar_reloj_dominio(datetime(2026, 12, 17, 10, 30))
    )
    repo.ejecutar_en_transaccion(
        lambda tx: tx.actualizar_reloj_dominio(datetime(2026, 12, 17, 10, 15))
    )
    assert repo.obtener_reloj_dominio() == datetime(2026, 12, 17, 10, 30)

    # Seed 5 C3 patients in EN_COLA directly in SQLite
    with abrir_conexion(db_path) as conn:
        for idx in range(1, 6):
            conn.execute(
                """
                INSERT INTO paciente (
                    paciente_id, episodio, estado, categoria, llegada_en, triage_en,
                    triage_event_id, ultimo_evento_en, estado_box
                ) VALUES (
                    ?, 1, 'EN_COLA', 3, '2026-12-17T09:55', '2026-12-17T10:00',
                    ?, '2026-12-17T10:00', 'SIN_ASIGNAR'
                )
                """,
                (f"PAC-{idx}", f"EV-TRI-{idx}"),
            )
        conn.commit()

    tiempos = TiemposObjetivo({1: 0, 2: 15, 3: 30, 4: 60, 5: 120})
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 35))

    res1 = ejecutar_evaluacion_temporal(repo, reloj, tiempos)
    assert res1.escalamientos == 0
    assert res1.alertas_excedido == 5
    assert res1.saturacion_emitida is True

    # Advance 30 min to 11:05 (> 2 * 30 min): all 5 escalate to C2
    reloj.avanzar(timedelta(minutes=30))
    res2 = ejecutar_evaluacion_temporal(repo, reloj, tiempos)
    assert res2.escalamientos == 5
    assert res2.alertas_excedido == 0
    assert res2.saturacion_emitida is False

    # Re-run at +5 min: idempotent in SQLite
    reloj.avanzar(timedelta(minutes=5))
    res3 = ejecutar_evaluacion_temporal(repo, reloj, tiempos)
    assert res3.escalamientos == 0
    assert res3.alertas_excedido == 0
    assert res3.saturacion_emitida is False

    with abrir_conexion(db_path) as conn:
        escalados = conn.execute("SELECT COUNT(*) FROM paciente WHERE escalada_a = 2").fetchone()[0]
        cambios = conn.execute(
            "SELECT COUNT(*) FROM cambio_estado WHERE tipo = 'escalamiento'"
        ).fetchone()[0]
        alertas = conn.execute("SELECT COUNT(*) FROM alerta").fetchone()[0]
    assert escalados == 5
    assert cambios == 5
    assert alertas == 6
