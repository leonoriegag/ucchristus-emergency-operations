"""Integration tests for CLI JSONL ingest (HU-01-04)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tests.dobles import RelojFijo
from urgencia.aplicacion.cargar_jsonl import cargar_jsonl
from urgencia.config import UrgenciaConfig
from urgencia.dominio.modelos import EstadoEpisodio
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

CORTE = datetime(2026, 12, 16, 12, 0)


def _repo(tmp_path: Path) -> RepositorioSQLite:
    db_path = tmp_path / "cargar.db"
    aplicar_migraciones(db_path)
    return RepositorioSQLite(db_path)


def _llegada(event_id: str = "EV-1", paciente_id: str = "PAC-1") -> str:
    return json.dumps(
        {
            "event_id": event_id,
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T10:00",
            "paciente_id": paciente_id,
        },
        ensure_ascii=False,
    )


def test_should_report_zeros_for_empty_file(tmp_path: Path) -> None:
    jsonl = tmp_path / "empty.jsonl"
    jsonl.write_text("", encoding="utf-8")
    repo = _repo(tmp_path)
    reloj = RelojFijo(CORTE)

    resumen = cargar_jsonl(jsonl, repo, reloj)

    assert resumen.recibidos == 0
    assert resumen.aceptados == 0
    assert resumen.duplicados == 0
    assert resumen.rechazados == []


def test_should_accept_one_valid_llegada(tmp_path: Path) -> None:
    jsonl = tmp_path / "one.jsonl"
    jsonl.write_text(_llegada() + "\n", encoding="utf-8")
    repo = _repo(tmp_path)

    resumen = cargar_jsonl(jsonl, repo, RelojFijo(CORTE))

    assert resumen.recibidos == 1
    assert resumen.aceptados == 1
    assert resumen.duplicados == 0
    assert repo.obtener_evento_original("EV-1") is not None


def test_should_continue_after_unparseable_line(tmp_path: Path) -> None:
    jsonl = tmp_path / "mixed.jsonl"
    jsonl.write_text("not-json\n" + _llegada() + "\n", encoding="utf-8")
    repo = _repo(tmp_path)

    resumen = cargar_jsonl(jsonl, repo, RelojFijo(CORTE))

    assert resumen.recibidos == 2
    assert resumen.aceptados == 1
    assert len(resumen.rechazados) == 1
    assert repo.obtener_evento_original("EV-1") is not None


def test_should_count_duplicates_on_second_load(tmp_path: Path) -> None:
    jsonl = tmp_path / "once.jsonl"
    jsonl.write_text(_llegada() + "\n", encoding="utf-8")
    repo = _repo(tmp_path)
    reloj = RelojFijo(CORTE)
    first = cargar_jsonl(jsonl, repo, reloj)
    second = cargar_jsonl(jsonl, repo, reloj)

    assert first.aceptados == 1
    assert second.aceptados == 0
    assert second.duplicados == 1
    paciente = repo.obtener_episodio("PAC-1")
    assert paciente is not None
    assert paciente.estado is EstadoEpisodio.REGISTRADO


def test_should_raise_when_file_missing(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    missing = tmp_path / "nope.jsonl"

    with pytest.raises(FileNotFoundError):
        cargar_jsonl(missing, repo, RelojFijo(CORTE))


def test_should_skip_lines_after_corte(tmp_path: Path) -> None:
    jsonl = tmp_path / "corte.jsonl"
    late = json.dumps(
        {
            "event_id": "EV-LATE",
            "tipo": "llegada",
            "fecha_hora": "2026-12-16T13:00",
            "paciente_id": "PAC-LATE",
        },
        ensure_ascii=False,
    )
    jsonl.write_text(_llegada() + "\n" + late + "\n", encoding="utf-8")
    repo = _repo(tmp_path)

    resumen = cargar_jsonl(jsonl, repo, RelojFijo(CORTE), corte=CORTE)

    assert resumen.recibidos == 1
    assert resumen.aceptados == 1
    assert repo.obtener_evento_original("EV-LATE") is None


def test_cli_cargar_empty_file_exits_zero(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    jsonl = tmp_path / "empty.jsonl"
    jsonl.write_text("", encoding="utf-8")
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_empty.db"))
    from urgencia.cli import main

    code = main(["cargar", str(jsonl)])

    assert code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["recibidos"] == 0
    assert payload["aceptados"] == 0
    assert payload["duplicados"] == 0
    assert payload["rechazados"] == []


def test_cli_cargar_without_corte_processes_late_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    jsonl = tmp_path / "late.jsonl"
    jsonl.write_text(
        _llegada()
        + "\n"
        + json.dumps(
            {
                "event_id": "EV-LATE-CLI",
                "tipo": "llegada",
                "fecha_hora": "2026-12-16T13:00",
                "paciente_id": "PAC-LATE-CLI",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_late.db"))
    from urgencia.cli import main

    code = main(["cargar", str(jsonl)])

    assert code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["recibidos"] == 2
    assert payload["aceptados"] == 2


def test_cli_cargar_prints_json_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    jsonl = tmp_path / "cli.jsonl"
    jsonl.write_text(_llegada() + "\n", encoding="utf-8")
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_cargar.db"))
    from urgencia.cli import main

    code = main(["cargar", str(jsonl)])

    assert code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["recibidos"] == 1
    assert payload["aceptados"] == 1


def test_cli_cargar_missing_file_exits_nonzero(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_missing.db"))
    from urgencia.cli import main

    code = main(["cargar", str(tmp_path / "missing.jsonl")])

    assert code != 0


def test_should_use_injected_referencia_not_wall_clock(tmp_path: Path) -> None:
    """SLA rows at a corte stay the same even if Reloj.ahora() differs."""
    from urgencia.aplicacion.consultar_cola import tiempos_objetivo_desde_config
    from urgencia.aplicacion.evaluacion_temporal import ejecutar_evaluacion_temporal
    from urgencia.config import UrgenciaConfig

    jsonl = tmp_path / "sla.jsonl"
    jsonl.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "event_id": "EV-L104",
                        "tipo": "llegada",
                        "fecha_hora": "2026-12-16T06:50",
                        "paciente_id": "PAC-104",
                    }
                ),
                json.dumps(
                    {
                        "event_id": "EV-T104",
                        "tipo": "triage",
                        "fecha_hora": "2026-12-16T07:00",
                        "paciente_id": "PAC-104",
                        "categoria": 4,
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    corte = datetime(2026, 12, 16, 11, 5)
    repo = _repo(tmp_path)
    cargar_jsonl(jsonl, repo, RelojFijo(corte))
    objetivos = tiempos_objetivo_desde_config(UrgenciaConfig().tiempos_objetivo)
    r1 = ejecutar_evaluacion_temporal(
        repo, RelojFijo(datetime(1999, 1, 1)), objetivos, referencia=corte
    )
    r2 = ejecutar_evaluacion_temporal(
        repo, RelojFijo(datetime(2099, 1, 1)), objetivos, referencia=corte
    )
    assert r1.escalamientos == 1
    assert r2.escalamientos == 0
    _, alertas = repo.listar_alertas(tipo="tiempo_excedido", paciente_id="PAC-104")
    assert len(alertas) == 1


def test_should_not_persist_temporal_alerts_from_load_alone(tmp_path: Path) -> None:
    """Ingest through 12:00 must not write SLA/escalation/saturation without evaluation."""
    ejemplos = json.loads(
        Path("05_urgencia/ejemplos_aceptacion.json").read_text(encoding="utf-8")
    )
    corte = datetime.fromisoformat(ejemplos["dia_completo"]["corte"])
    db_path = tmp_path / "cargar.db"
    repo = _repo(tmp_path)
    cargar_jsonl(Path("05_urgencia/eventos.jsonl"), repo, RelojFijo(corte), corte=corte)

    _, saturacion = repo.listar_alertas(tipo="saturacion", limit=100)
    _, excedido = repo.listar_alertas(tipo="tiempo_excedido", limit=500)
    assert saturacion == []
    assert excedido == []
    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM cambio_estado WHERE tipo = 'escalamiento'"
        ).fetchone()[0]
    assert count == 0


def test_should_not_call_beds_or_temporal_eval_during_load(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jsonl = tmp_path / "nobeds.jsonl"
    jsonl.write_text(_llegada() + "\n", encoding="utf-8")
    repo = _repo(tmp_path)
    spy_eval = MagicMock()
    spy_camas = MagicMock()
    spy_http_post = MagicMock()
    monkeypatch.setattr(
        "urgencia.aplicacion.evaluacion_temporal.ejecutar_evaluacion_temporal",
        spy_eval,
    )
    monkeypatch.setattr(
        "urgencia.infraestructura.camas.conector_http.ConectorCamasHTTP.asignar_box",
        spy_camas,
    )
    monkeypatch.setattr("httpx.Client.post", spy_http_post)
    config = UrgenciaConfig(
        URGENCIA_BD=tmp_path / "cargar.db",
        URL_CAMAS="http://127.0.0.1:1",
    )

    resumen = cargar_jsonl(jsonl, repo, RelojFijo(CORTE))

    assert resumen.aceptados == 1
    spy_eval.assert_not_called()
    spy_camas.assert_not_called()
    spy_http_post.assert_not_called()
    assert config.URL_CAMAS.endswith(":1")


def test_should_process_late_line_when_corte_is_omitted(tmp_path: Path) -> None:
    jsonl = tmp_path / "late.jsonl"
    jsonl.write_text(
        _llegada()
        + "\n"
        + json.dumps(
            {
                "event_id": "EV-LATE",
                "tipo": "llegada",
                "fecha_hora": "2026-12-16T13:00",
                "paciente_id": "PAC-LATE",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    repo = _repo(tmp_path)

    resumen = cargar_jsonl(jsonl, repo, RelojFijo(CORTE))

    assert resumen.recibidos == 2
    assert resumen.aceptados == 2
    assert repo.obtener_evento_original("EV-LATE") is not None


def test_should_reject_out_of_order_line_and_continue(tmp_path: Path) -> None:
    jsonl = tmp_path / "ooo.jsonl"
    jsonl.write_text(
        "\n".join(
            [
                _llegada("EV-OOO-L", "PAC-OOO"),
                json.dumps(
                    {
                        "event_id": "EV-OOO-T",
                        "tipo": "triage",
                        "fecha_hora": "2026-12-16T09:00",
                        "paciente_id": "PAC-OOO",
                        "categoria": 3,
                    },
                    ensure_ascii=False,
                ),
                _llegada("EV-OOO-2", "PAC-OOO-2"),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    repo = _repo(tmp_path)

    resumen = cargar_jsonl(jsonl, repo, RelojFijo(CORTE))

    assert resumen.recibidos == 3
    assert resumen.aceptados == 2
    assert any(
        item.event_id == "EV-OOO-T" and item.motivo_codigo == "tiempo_no_monotonico"
        for item in resumen.rechazados
    )
    assert repo.obtener_evento_original("EV-OOO-2") is not None
