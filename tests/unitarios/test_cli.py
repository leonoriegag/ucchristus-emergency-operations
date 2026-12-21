"""Unit tests for the urgencia CLI entrypoint."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from urgencia.cli import build_parser, main


def test_should_parse_servir_command_with_defaults_when_no_flags_given() -> None:
    """Verify CLI parser defaults for the servir subcommand."""
    # Arrange
    parser = build_parser()

    # Act
    args = parser.parse_args(["servir"])

    # Assert
    assert args.command == "servir"
    assert args.host == "127.0.0.1"
    assert args.port == 8000


def test_should_run_uvicorn_when_servir_command_executed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify main(['servir', ...]) invokes uvicorn.run with the configured host and port."""
    # Arrange
    mock_run = MagicMock()
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_test.db"))
    monkeypatch.setattr("urgencia.cli.uvicorn.run", mock_run)

    # Act
    exit_code = main(["servir", "--host", "0.0.0.0", "--port", "8080"])

    # Assert
    assert exit_code == 0
    mock_run.assert_called_once()
    _, kwargs = mock_run.call_args
    assert kwargs["host"] == "0.0.0.0"
    assert kwargs["port"] == 8080


def test_should_parse_evaluar_command() -> None:
    """Verify CLI parser accepts the evaluar subcommand."""
    parser = build_parser()
    args = parser.parse_args(["evaluar"])
    assert args.command == "evaluar"
    assert args.referencia is None


def test_should_pass_referencia_to_temporal_cycle(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify evaluar --referencia is forwarded as the evaluation corte."""
    from datetime import datetime

    mock_ciclo = MagicMock(return_value=object())
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_eval_ref.db"))
    monkeypatch.setattr("urgencia.cli.ejecutar_ciclo_temporal", mock_ciclo)

    exit_code = main(["evaluar", "--referencia", "2026-12-16T12:00"])

    assert exit_code == 0
    _, kwargs = mock_ciclo.call_args
    assert kwargs["referencia"] == datetime(2026, 12, 16, 12, 0)


def test_should_execute_temporal_cycle_when_evaluar_command_executed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify main(['evaluar']) applies migrations and runs one temporal cycle."""
    mock_ciclo = MagicMock(return_value=object())
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_eval.db"))
    monkeypatch.setattr("urgencia.cli.ejecutar_ciclo_temporal", mock_ciclo)

    exit_code = main(["evaluar"])

    assert exit_code == 0
    mock_ciclo.assert_called_once()
    _, kwargs = mock_ciclo.call_args
    assert kwargs["referencia"] is None


def test_should_return_nonzero_when_referencia_timestamp_is_invalid(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Invalid --referencia must exit 1 without running the temporal cycle."""
    mock_ciclo = MagicMock(return_value=object())
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_eval_bad.db"))
    monkeypatch.setattr("urgencia.cli.ejecutar_ciclo_temporal", mock_ciclo)

    exit_code = main(["evaluar", "--referencia", "not-a-timestamp"])

    assert exit_code == 1
    mock_ciclo.assert_not_called()


def test_should_return_nonzero_when_corte_timestamp_is_invalid(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Invalid --corte must exit 1 without loading the file."""
    mock_cargar = MagicMock()
    jsonl = tmp_path / "x.jsonl"
    jsonl.write_text("", encoding="utf-8")
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_cargar_bad.db"))
    monkeypatch.setattr("urgencia.cli.cargar_jsonl", mock_cargar)

    exit_code = main(["cargar", str(jsonl), "--corte", "bad"])

    assert exit_code == 1
    mock_cargar.assert_not_called()


def test_should_return_nonzero_when_evaluar_cycle_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify main(['evaluar']) returns exit code 1 when ejecutar_ciclo_temporal returns None."""
    mock_ciclo = MagicMock(return_value=None)
    monkeypatch.setenv("URGENCIA_BD", str(tmp_path / "cli_eval_fail.db"))
    monkeypatch.setattr("urgencia.cli.ejecutar_ciclo_temporal", mock_ciclo)

    exit_code = main(["evaluar"])

    assert exit_code == 1
    mock_ciclo.assert_called_once()
