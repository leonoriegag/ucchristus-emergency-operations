"""Tests for scripts/verificar_ejemplos.py oracle runner."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def test_should_fail_when_expected_cola_order_is_swapped(tmp_path: Path) -> None:
    """A swapped cola_esperada must make the script exit non-zero."""
    jsonl = tmp_path / "mini.jsonl"
    jsonl.write_text(
        json.dumps(
            {
                "event_id": "EV-A",
                "tipo": "llegada",
                "fecha_hora": "2026-12-16T10:00",
                "paciente_id": "PAC-A",
            }
        )
        + "\n"
        + json.dumps(
            {
                "event_id": "EV-TA",
                "tipo": "triage",
                "fecha_hora": "2026-12-16T10:01",
                "paciente_id": "PAC-A",
                "categoria": 3,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    ejemplos = {
        "dia_completo": {
            "corte": "2026-12-16T11:00",
            "eventos_hasta_el_corte": 2,
            "duplicados_ignorados": 0,
            "rechazados": [],
            "cola_esperada": [
                {
                    "paciente_id": "PAC-Z",
                    "categoria_efectiva": 2,
                    "escalada": True,
                }
            ],
            "alertas_saturacion_a_lo_largo_del_dia": [],
        }
    }
    ejemplos_path = tmp_path / "ejemplos.json"
    ejemplos_path.write_text(json.dumps(ejemplos), encoding="utf-8")

    env = os.environ.copy()
    env["PYTHONPATH"] = "src"
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/verificar_ejemplos.py",
            "--jsonl",
            str(jsonl),
            "--ejemplos",
            str(ejemplos_path),
            "--bd",
            str(tmp_path / "v.db"),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 1
    assert "MISMATCH" in proc.stderr


def test_should_exit_two_when_oracle_file_is_missing_required_keys(tmp_path: Path) -> None:
    """Structural oracle errors map to exit 2, not a traceback."""
    jsonl = tmp_path / "mini.jsonl"
    jsonl.write_text("{}\n", encoding="utf-8")
    ejemplos_path = tmp_path / "empty.json"
    ejemplos_path.write_text("{}", encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = "src"
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/verificar_ejemplos.py",
            "--jsonl",
            str(jsonl),
            "--ejemplos",
            str(ejemplos_path),
            "--bd",
            str(tmp_path / "v2.db"),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 2
    assert "ERROR" in proc.stderr
