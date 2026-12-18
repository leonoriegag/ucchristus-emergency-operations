"""Integration tests for POST /eventos and POST /eventos/lote reception auditing."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import abrir_conexion


def _make_client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "urgencia_api.db"
    config = UrgenciaConfig(URGENCIA_BD=db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0, 0))
    app = create_app(config=config, reloj=reloj)
    return TestClient(app), db_path


def test_should_return_201_for_accepted_and_200_for_duplicate_events(tmp_path: Path) -> None:
    """Verify POST /eventos returns 201 for accepted and 200 for duplicate events."""
    client, db_path = _make_client(tmp_path)
    payload = {
        "event_id": "EV-API-1",
        "paciente_id": "PAC-API-1",
        "tipo": "llegada",
        "fecha_hora": "2026-12-17T10:00",
    }

    resp1 = client.post("/eventos", json=payload)
    resp2 = client.post("/eventos", json=payload)

    assert resp1.status_code == 201
    assert resp1.json()["resultado"] == "aceptado"
    assert resp1.json()["episodio"] == 1
    assert resp1.json()["estado"] == "REGISTRADO"

    assert resp2.status_code == 200
    assert resp2.json() == {
        "resultado": "duplicado",
        "event_id": "EV-API-1",
        "paciente_id": "PAC-API-1",
    }

    with abrir_conexion(db_path) as conn:
        rows = conn.execute(
            "SELECT resultado, motivo_codigo FROM evento_recibido "
            "WHERE event_id = 'EV-API-1' ORDER BY id;"
        ).fetchall()
    assert [tuple(r) for r in rows] == [("aceptado", None), ("duplicado", None)]


def test_should_return_400_and_persist_audit_for_malformed_json_and_missing_ids(
    tmp_path: Path,
) -> None:
    """Verify malformed JSON and missing identifiers return 400 and persist to evento_recibido."""
    client, db_path = _make_client(tmp_path)

    resp_bad = client.post(
        "/eventos",
        content=b"{malformed-json",
        headers={"Content-Type": "application/json"},
    )
    resp_missing = client.post(
        "/eventos",
        json={"paciente_id": "PAC-NO-ID", "tipo": "llegada"},
    )

    assert resp_bad.status_code == 400
    assert resp_bad.json()["error"]["codigo"] == "payload_invalido"

    assert resp_missing.status_code == 400
    assert resp_missing.json()["error"]["codigo"] == "payload_invalido"

    with abrir_conexion(db_path) as conn:
        rows = conn.execute(
            "SELECT event_id, resultado, motivo_codigo FROM evento_recibido ORDER BY id;"
        ).fetchall()
    assert len(rows) == 2
    assert str(rows[0]["event_id"]).startswith("INVALID:")
    assert rows[0]["resultado"] == "rechazado"
    assert rows[0]["motivo_codigo"] == "payload_invalido"
    assert str(rows[1]["event_id"]).startswith("INVALID:")
    assert rows[1]["motivo_codigo"] == "payload_invalido"


def test_should_return_422_and_audit_domain_rejection_and_inconsistent_duplicate(
    tmp_path: Path,
) -> None:
    """Verify 422 responses for domain rejections and duplicado_inconsistente."""
    client, db_path = _make_client(tmp_path)

    resp_unknown = client.post(
        "/eventos",
        json={
            "event_id": "EV-UNK",
            "paciente_id": "PAC-UNK",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T10:00",
            "categoria": 2,
        },
    )
    assert resp_unknown.status_code == 422
    assert resp_unknown.json()["motivo_codigo"] == "paciente_desconocido"

    resp_conflict = client.post(
        "/eventos",
        json={
            "event_id": "EV-UNK",
            "paciente_id": "PAC-UNK",
            "tipo": "triage",
            "fecha_hora": "2026-12-17T10:05",
            "categoria": 3,
        },
    )
    assert resp_conflict.status_code == 422
    assert resp_conflict.json()["motivo_codigo"] == "duplicado_inconsistente"

    with abrir_conexion(db_path) as conn:
        rows = conn.execute(
            "SELECT resultado, motivo_codigo FROM evento_recibido "
            "WHERE event_id = 'EV-UNK' ORDER BY id;"
        ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("rechazado", "paciente_desconocido"),
        ("rechazado", "duplicado_inconsistente"),
    ]


def test_should_process_batch_independently_and_audit_all_items(tmp_path: Path) -> None:
    """Verify POST /eventos/lote processes and audits valid, duplicate, and rejected items."""
    client, db_path = _make_client(tmp_path)

    batch = {
        "eventos": [
            {
                "event_id": "EV-B1",
                "paciente_id": "PAC-B1",
                "tipo": "llegada",
                "fecha_hora": "2026-12-17T10:00",
            },
            {
                "event_id": "EV-B1",
                "paciente_id": "PAC-B1",
                "tipo": "llegada",
                "fecha_hora": "2026-12-17T10:00",
            },
            {
                "event_id": "EV-B2",
                "paciente_id": "PAC-MISSING",
                "tipo": "triage",
                "fecha_hora": "2026-12-17T10:01",
                "categoria": 2,
            },
        ]
    }
    resp = client.post("/eventos/lote", json=batch)
    assert resp.status_code == 200
    body = resp.json()
    assert body["recibidos"] == 3
    assert body["aceptados"] == 1
    assert body["duplicados"] == 1
    assert len(body["rechazados"]) == 1
    assert body["rechazados"][0]["event_id"] == "EV-B2"
    assert body["rechazados"][0]["motivo_codigo"] == "paciente_desconocido"

    with abrir_conexion(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM evento_recibido;").fetchone()[0]
    assert count == 3


def test_should_preserve_domain_tables_and_clock_on_api_duplicates_and_inconsistent_batch(
    tmp_path: Path,
) -> None:
    """Verify POST /eventos and /eventos/lote duplicates leave domain tables untouched."""
    client, db_path = _make_client(tmp_path)

    resp_init = client.post(
        "/eventos",
        json={
            "event_id": "EV-ISO-1",
            "paciente_id": "PAC-ISO-1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:00",
        },
    )
    assert resp_init.status_code == 201

    def _snapshot() -> tuple[int, int, int, str | None, str]:
        with abrir_conexion(db_path) as conn:
            cambios = conn.execute("SELECT COUNT(*) FROM cambio_estado;").fetchone()[0]
            alertas = conn.execute("SELECT COUNT(*) FROM alerta;").fetchone()[0]
            asignaciones = conn.execute("SELECT COUNT(*) FROM asignacion_box;").fetchone()[0]
            reloj_row = conn.execute(
                "SELECT reloj_de_dominio FROM sistema WHERE id = 1;"
            ).fetchone()
            estado_row = conn.execute(
                "SELECT estado FROM paciente WHERE paciente_id = 'PAC-ISO-1';"
            ).fetchone()
        return (
            int(cambios),
            int(alertas),
            int(asignaciones),
            str(reloj_row[0]) if reloj_row else None,
            str(estado_row[0]),
        )

    before = _snapshot()

    # Key-reordered raw JSON duplicate -> 200 duplicado
    resp_dup = client.post(
        "/eventos",
        content=(
            b'{"fecha_hora":"2026-12-17T10:00","tipo":"llegada",'
            b'"paciente_id":"PAC-ISO-1","event_id":"EV-ISO-1"}'
        ),
        headers={"Content-Type": "application/json"},
    )
    assert resp_dup.status_code == 200
    assert resp_dup.json()["resultado"] == "duplicado"
    assert _snapshot() == before

    # Conflicting payload with same event_id -> 422 duplicado_inconsistente
    resp_inc = client.post(
        "/eventos",
        json={
            "event_id": "EV-ISO-1",
            "paciente_id": "PAC-ISO-1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:05",
        },
    )
    assert resp_inc.status_code == 422
    assert resp_inc.json()["motivo_codigo"] == "duplicado_inconsistente"
    assert _snapshot() == before

    # Batch with duplicate + inconsistent duplicate + subsequent valid event
    resp_batch = client.post(
        "/eventos/lote",
        json={
            "eventos": [
                {
                    "event_id": "EV-ISO-1",
                    "paciente_id": "PAC-ISO-1",
                    "tipo": "llegada",
                    "fecha_hora": "2026-12-17T10:00",
                },
                {
                    "event_id": "EV-ISO-1",
                    "paciente_id": "PAC-ISO-1",
                    "tipo": "llegada",
                    "fecha_hora": "2026-12-17T10:09",
                },
                {
                    "event_id": "EV-ISO-2",
                    "paciente_id": "PAC-ISO-1",
                    "tipo": "triage",
                    "fecha_hora": "2026-12-17T10:10",
                    "categoria": 3,
                },
            ]
        },
    )
    assert resp_batch.status_code == 200
    body = resp_batch.json()
    assert body["recibidos"] == 3
    assert body["aceptados"] == 1
    assert body["duplicados"] == 1
    assert len(body["rechazados"]) == 1
    assert body["rechazados"][0]["motivo_codigo"] == "duplicado_inconsistente"

    with abrir_conexion(db_path) as conn:
        cambios_after = conn.execute("SELECT COUNT(*) FROM cambio_estado;").fetchone()[0]
    assert cambios_after == before[0] + 1


def test_should_resolve_concurrent_sqlite_event_id_requests_without_500(tmp_path: Path) -> None:
    """Verify simultaneous POST /eventos with same event_id resolve cleanly under SQLite WAL."""
    db_path = tmp_path / "urgencia_concurrent.db"
    config = UrgenciaConfig(URGENCIA_BD=db_path)
    reloj = RelojFijo(datetime(2026, 12, 17, 10, 0, 0))
    app = create_app(config=config, reloj=reloj)

    # Identical concurrent race
    with TestClient(app) as client:
        barrier = threading.Barrier(2)
        payload = {
            "event_id": "EV-CONC-1",
            "paciente_id": "PAC-CONC-1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:00",
        }

        def _send_identical() -> tuple[int, dict[str, object]]:
            barrier.wait(timeout=5)
            r = client.post("/eventos", json=payload)
            return r.status_code, r.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            res_a, res_b = list(pool.map(lambda _: _send_identical(), range(2)))

        statuses = sorted([res_a[0], res_b[0]])
        assert statuses == [200, 201]
        assert sorted([str(res_a[1]["resultado"]), str(res_b[1]["resultado"])]) == [
            "aceptado",
            "duplicado",
        ]

        # Conflicting concurrent race
        barrier2 = threading.Barrier(2)
        payload_orig = {
            "event_id": "EV-CONC-2",
            "paciente_id": "PAC-CONC-2",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:01",
        }
        payload_diff = {
            "event_id": "EV-CONC-2",
            "paciente_id": "PAC-CONC-2",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:05",
        }

        def _send_payload(p: dict[str, object]) -> tuple[int, dict[str, object]]:
            barrier2.wait(timeout=5)
            r = client.post("/eventos", json=p)
            return r.status_code, r.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            r_c1, r_c2 = list(pool.map(_send_payload, [payload_orig, payload_diff]))

        assert sorted([r_c1[0], r_c2[0]]) == [201, 422]
        rejected = r_c1[1] if r_c1[0] == 422 else r_c2[1]
        assert rejected["motivo_codigo"] == "duplicado_inconsistente"

    with abrir_conexion(db_path) as conn:
        cambios = conn.execute("SELECT COUNT(*) FROM cambio_estado;").fetchone()[0]
        recibidos_1 = conn.execute(
            "SELECT COUNT(*) FROM evento_recibido WHERE event_id = 'EV-CONC-1';"
        ).fetchone()[0]
        recibidos_2 = conn.execute(
            "SELECT COUNT(*) FROM evento_recibido WHERE event_id = 'EV-CONC-2';"
        ).fetchone()[0]
    assert cambios == 2
    assert recibidos_1 == 2
    assert recibidos_2 == 2


def test_should_classify_repeated_event_id_missing_paciente_id_without_500(tmp_path: Path) -> None:
    """Verify repeated event_id missing paciente_id resolves without HTTP 500."""
    client, db_path = _make_client(tmp_path)

    resp1 = client.post(
        "/eventos",
        json={
            "event_id": "EV-MISS-PAC-1",
            "paciente_id": "PAC-MP-1",
            "tipo": "llegada",
            "fecha_hora": "2026-12-17T10:00",
        },
    )
    assert resp1.status_code == 201

    resp_inconsistent = client.post("/eventos", json={"event_id": "EV-MISS-PAC-1"})
    assert resp_inconsistent.status_code == 422
    assert resp_inconsistent.json()["motivo_codigo"] == "duplicado_inconsistente"

    # Also verify identical replay of a payload that originally omitted paciente_id
    resp_bad_1 = client.post("/eventos", json={"event_id": "EV-MISS-PAC-2"})
    assert resp_bad_1.status_code == 400
    resp_bad_dup = client.post("/eventos", json={"event_id": "EV-MISS-PAC-2"})
    assert resp_bad_dup.status_code == 200
    assert resp_bad_dup.json()["resultado"] == "duplicado"

    with abrir_conexion(db_path) as conn:
        rows_1 = conn.execute(
            "SELECT resultado, motivo_codigo FROM evento_recibido "
            "WHERE event_id = 'EV-MISS-PAC-1' ORDER BY id;"
        ).fetchall()
        rows_2 = conn.execute(
            "SELECT resultado, motivo_codigo FROM evento_recibido "
            "WHERE event_id = 'EV-MISS-PAC-2' ORDER BY id;"
        ).fetchall()
    assert [tuple(r) for r in rows_1] == [
        ("aceptado", None),
        ("rechazado", "duplicado_inconsistente"),
    ]
    assert [tuple(r) for r in rows_2] == [
        ("rechazado", "payload_invalido"),
        ("duplicado", None),
    ]
