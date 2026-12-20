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


def test_should_persist_event_reentry_box_and_rollback_audit_in_sqlite(tmp_path: Path) -> None:
    """Verify atomic episode + cambio_estado persistence, re-entry, box command, and rollback."""
    from dataclasses import replace

    from urgencia.dominio.estados import aplicar_evento
    from urgencia.dominio.modelos import (
        CambioEstadoDominio,
        EstadoBox,
        EventoDominio,
    )
    from urgencia.infraestructura.persistencia.bd import abrir_conexion

    db_path = tmp_path / "urgencia_audit.db"
    aplicar_migraciones(db_path)
    repo = RepositorioSQLite(db_path)

    # 1. Accepted lifecycle: llegada -> triage -> box command -> inicio_atencion -> alta
    ev_llegada = EventoDominio(
        event_id="EV-1",
        paciente_id="PAC-10",
        tipo="llegada",
        fecha_hora=datetime(2026, 12, 17, 10, 0),
    )
    res1 = aplicar_evento(None, ev_llegada)
    assert res1.aceptado and res1.episodio_nuevo and res1.cambio_estado
    repo.ejecutar_en_transaccion(
        lambda tx: tx.guardar_episodio(res1.episodio_nuevo, res1.cambio_estado)
    )

    ev_triage = EventoDominio(
        event_id="EV-2",
        paciente_id="PAC-10",
        tipo="triage",
        fecha_hora=datetime(2026, 12, 17, 10, 5),
        categoria=3,
    )
    res2 = aplicar_evento(res1.episodio_nuevo, ev_triage)
    assert res2.aceptado and res2.episodio_nuevo and res2.cambio_estado
    repo.ejecutar_en_transaccion(
        lambda tx: tx.guardar_episodio(res2.episodio_nuevo, res2.cambio_estado)
    )

    # Box assignment command
    ep_box = replace(res2.episodio_nuevo, estado_box=EstadoBox.BOX_ASIGNADO, box="BOX-2")
    cambio_box = CambioEstadoDominio(
        paciente_id="PAC-10",
        episodio=1,
        tipo="box",
        desde="SIN_ASIGNAR",
        hasta="BOX_ASIGNADO",
        ocurrido_en=datetime(2026, 12, 17, 10, 6),
        registrado_en=datetime(2026, 12, 17, 10, 6),
        causa_tipo="comando",
        causa_id="box:PAC-10:EV-2",
        detalle="BOX-2",
    )
    repo.ejecutar_en_transaccion(lambda tx: tx.guardar_episodio(ep_box, cambio_box))

    ev_atencion = EventoDominio(
        event_id="EV-3",
        paciente_id="PAC-10",
        tipo="inicio_atencion",
        fecha_hora=datetime(2026, 12, 17, 10, 10),
        box="BOX-2",
    )
    res3 = aplicar_evento(ep_box, ev_atencion)
    assert res3.aceptado and res3.episodio_nuevo and res3.cambio_estado
    repo.ejecutar_en_transaccion(
        lambda tx: tx.guardar_episodio(res3.episodio_nuevo, res3.cambio_estado)
    )

    ev_alta = EventoDominio(
        event_id="EV-4",
        paciente_id="PAC-10",
        tipo="alta",
        fecha_hora=datetime(2026, 12, 17, 10, 30),
    )
    res4 = aplicar_evento(res3.episodio_nuevo, ev_alta)
    assert res4.aceptado and res4.episodio_nuevo and res4.cambio_estado
    repo.ejecutar_en_transaccion(
        lambda tx: tx.guardar_episodio(res4.episodio_nuevo, res4.cambio_estado)
    )

    # 2. Re-entry after CERRADO increments episodio to 2
    ev_reingreso = EventoDominio(
        event_id="EV-5",
        paciente_id="PAC-10",
        tipo="llegada",
        fecha_hora=datetime(2026, 12, 17, 12, 0),
    )
    res5 = aplicar_evento(res4.episodio_nuevo, ev_reingreso)
    assert res5.aceptado and res5.episodio_nuevo and res5.cambio_estado
    repo.ejecutar_en_transaccion(
        lambda tx: tx.guardar_episodio(res5.episodio_nuevo, res5.cambio_estado)
    )

    # 3. Rollback on exception leaves no orphan paciente or cambio_estado rows
    ev_new_patient = EventoDominio(
        event_id="EV-6",
        paciente_id="PAC-ROLLBACK",
        tipo="llegada",
        fecha_hora=datetime(2026, 12, 17, 12, 5),
    )
    res_rb = aplicar_evento(None, ev_new_patient)
    assert res_rb.aceptado and res_rb.episodio_nuevo and res_rb.cambio_estado

    with pytest.raises(RuntimeError, match="tx_abort"):
        def _failing_save(tx: Repositorio) -> None:
            assert res_rb.episodio_nuevo is not None
            tx.guardar_episodio(res_rb.episodio_nuevo, res_rb.cambio_estado)
            raise RuntimeError("tx_abort")

        repo.ejecutar_en_transaccion(_failing_save)

    with abrir_conexion(db_path) as conn:
        rows = conn.execute(
            """
            SELECT episodio, tipo, desde, hasta, causa_tipo, causa_id, detalle_json
            FROM cambio_estado
            WHERE paciente_id = 'PAC-10'
            ORDER BY id ASC;
            """
        ).fetchall()
        rb_paciente = conn.execute(
            "SELECT COUNT(*) FROM paciente WHERE paciente_id = 'PAC-ROLLBACK';"
        ).fetchone()[0]
        rb_cambio = conn.execute(
            "SELECT COUNT(*) FROM cambio_estado WHERE paciente_id = 'PAC-ROLLBACK';"
        ).fetchone()[0]

    assert len(rows) == 6
    resumen = [
        (r["episodio"], r["tipo"], r["desde"], r["hasta"], r["causa_tipo"], r["causa_id"])
        for r in rows
    ]
    assert resumen == [
        (1, "transicion", "", "REGISTRADO", "evento", "EV-1"),
        (1, "transicion", "REGISTRADO", "EN_COLA", "evento", "EV-2"),
        (1, "box", "SIN_ASIGNAR", "BOX_ASIGNADO", "comando", "box:PAC-10:EV-2"),
        (1, "transicion", "EN_COLA", "EN_ATENCION", "evento", "EV-3"),
        (1, "transicion", "EN_ATENCION", "CERRADO", "evento", "EV-4"),
        (2, "transicion", "", "REGISTRADO", "evento", "EV-5"),
    ]
    assert rb_paciente == 0
    assert rb_cambio == 0

    # 4. Direct registrar_cambio_estado call (both standalone and in transaction)
    repo.registrar_cambio_estado(
        CambioEstadoDominio(
            paciente_id="PAC-10",
            episodio=2,
            tipo="box",
            desde="SIN_ASIGNAR",
            hasta="PENDIENTE_DE_BOX",
            ocurrido_en=datetime(2026, 12, 17, 12, 10),
            registrado_en=datetime(2026, 12, 17, 12, 10),
            causa_tipo="comando",
            causa_id="box:PAC-10:EV-5",
            detalle="http_503",
        )
    )
    with abrir_conexion(db_path) as conn:
        ultimo = conn.execute(
            """
            SELECT episodio, tipo, desde, hasta, causa_tipo, causa_id
            FROM cambio_estado
            WHERE paciente_id = 'PAC-10'
            ORDER BY id DESC
            LIMIT 1;
            """
        ).fetchone()
    assert tuple(ultimo) == (
        2,
        "box",
        "SIN_ASIGNAR",
        "PENDIENTE_DE_BOX",
        "comando",
        "box:PAC-10:EV-5",
    )
