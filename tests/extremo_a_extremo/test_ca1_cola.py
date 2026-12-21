"""Named CA1 queue acceptance test (HU-08-03)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from tests.dobles import RelojFijo
from urgencia.api.app import create_app
from urgencia.aplicacion.cargar_jsonl import cargar_jsonl
from urgencia.aplicacion.consultar_cola import tiempos_objetivo_desde_config
from urgencia.aplicacion.evaluacion_temporal import ejecutar_evaluacion_temporal
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

DATASET = Path("05_urgencia/eventos.jsonl")
EJEMPLOS = Path("05_urgencia/ejemplos_aceptacion.json")


def test_should_match_ca1_queue_from_acceptance_file(tmp_path: Path) -> None:
    """Queue at 11:05 for PAC-101..104 matches criterios_1_y_2.cola_esperada from file."""
    ejemplos = json.loads(EJEMPLOS.read_text(encoding="utf-8"))
    ca12 = ejemplos["criterios_1_y_2"]
    corte = datetime.fromisoformat(ca12["corte"])
    esperada = ca12["cola_esperada"]
    db_path = tmp_path / "ca1.db"
    config = UrgenciaConfig(URGENCIA_BD=db_path)
    aplicar_migraciones(db_path)
    reloj = RelojFijo(corte)
    repo = RepositorioSQLite(db_path)

    pacientes = {"PAC-101", "PAC-102", "PAC-103", "PAC-104"}
    filtered = tmp_path / "ca1.jsonl"
    lines: list[str] = []
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if ev.get("paciente_id") in pacientes and ev.get("fecha_hora", "") <= ca12["corte"]:
            lines.append(line)
    filtered.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cargar_jsonl(filtered, repo, reloj, corte=corte)
    ejecutar_evaluacion_temporal(
        repo, reloj, tiempos_objetivo_desde_config(config.tiempos_objetivo)
    )

    app = create_app(config=config, reloj=reloj)
    cola = TestClient(app).get("/cola", params={"referencia": ca12["corte"]}).json()["cola"]
    assert len(cola) == len(esperada)
    for actual, exp in zip(cola, esperada, strict=True):
        assert actual["paciente_id"] == exp["paciente_id"]
        assert actual["categoria_efectiva"] == exp["categoria_efectiva"]
        assert actual["escalada"] == exp["escalada"]
        assert actual["motivo"] == exp["motivo"]
