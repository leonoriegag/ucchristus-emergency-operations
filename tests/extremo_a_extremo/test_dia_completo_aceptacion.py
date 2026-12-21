"""Full-day 12:00 oracle, CA3/CA4, and saturation-day replay."""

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
from urgencia.dominio.modelos import ResultadoRecepcion
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

DATASET = Path("05_urgencia/eventos.jsonl")
EJEMPLOS = Path("05_urgencia/ejemplos_aceptacion.json")


def _setup(tmp_path: Path, name: str) -> tuple[UrgenciaConfig, RepositorioSQLite, RelojFijo]:
    db_path = tmp_path / name
    config = UrgenciaConfig(URGENCIA_BD=db_path)
    aplicar_migraciones(db_path)
    return config, RepositorioSQLite(db_path), RelojFijo(datetime(2026, 12, 16, 12, 0))


def test_should_match_dia_completo_oracle_from_file(tmp_path: Path) -> None:
    """12:00 cut matches dia_completo counts and cola from ejemplos_aceptacion.json."""
    ejemplos = json.loads(EJEMPLOS.read_text(encoding="utf-8"))
    dia = ejemplos["dia_completo"]
    corte = datetime.fromisoformat(dia["corte"])
    config, repo, reloj = _setup(tmp_path, "dia.db")
    resumen = cargar_jsonl(DATASET, repo, reloj, corte=corte)
    ejecutar_evaluacion_temporal(
        repo,
        reloj,
        tiempos_objetivo_desde_config(config.tiempos_objetivo),
        referencia=corte,
    )

    assert resumen.recibidos == dia["eventos_hasta_el_corte"]
    assert resumen.duplicados == dia["duplicados_ignorados"]
    rechazados_ids = {item.event_id for item in resumen.rechazados}
    assert rechazados_ids == set(dia["rechazados"])

    app = create_app(config=config, reloj=reloj)
    cola = TestClient(app).get("/cola", params={"referencia": dia["corte"]}).json()["cola"]
    esperada = dia["cola_esperada"]
    assert len(cola) == len(esperada)
    for actual, exp in zip(cola, esperada, strict=True):
        assert actual["paciente_id"] == exp["paciente_id"]
        assert actual["categoria_efectiva"] == exp["categoria_efectiva"]
        assert actual["escalada"] == exp["escalada"]


def test_should_treat_sequential_same_event_id_as_ca3_duplicate(tmp_path: Path) -> None:
    """CA3: a second identical event_id is duplicado with no second transition."""
    from urgencia.aplicacion.procesar_evento import procesar_evento_dict

    config, repo, reloj = _setup(tmp_path, "ca3.db")
    payload = {
        "event_id": "EV-CA3",
        "tipo": "llegada",
        "fecha_hora": "2026-12-16T10:00",
        "paciente_id": "PAC-CA3",
    }
    first = procesar_evento_dict(payload, repo, reloj)
    second = procesar_evento_dict(payload, repo, reloj)
    assert first.resultado is ResultadoRecepcion.ACEPTADO
    assert second.resultado is ResultadoRecepcion.DUPLICADO
    episodio = repo.obtener_episodio("PAC-CA3")
    assert episodio is not None
    assert episodio.episodio == 1


def test_should_list_dataset_ca4_rejections_from_file(tmp_path: Path) -> None:
    """CA4 rejection ids come from dia_completo.rechazados in the JSON file."""
    ejemplos = json.loads(EJEMPLOS.read_text(encoding="utf-8"))
    dia = ejemplos["dia_completo"]
    corte = datetime.fromisoformat(dia["corte"])
    _, repo, reloj = _setup(tmp_path, "ca4.db")
    resumen = cargar_jsonl(DATASET, repo, reloj, corte=corte)
    assert {item.event_id for item in resumen.rechazados} == set(dia["rechazados"])


def test_should_match_saturation_day_on_second_replay_only(tmp_path: Path) -> None:
    """12:00 eval must not invent afternoon saturations; day replay matches the file list."""
    ejemplos = json.loads(EJEMPLOS.read_text(encoding="utf-8"))
    dia = ejemplos["dia_completo"]
    corte_12 = datetime.fromisoformat(dia["corte"])
    stamps = [datetime.fromisoformat(s) for s in dia["alertas_saturacion_a_lo_largo_del_dia"]]
    config, repo, reloj = _setup(tmp_path, "sat12.db")
    cargar_jsonl(DATASET, repo, reloj, corte=corte_12)
    ejecutar_evaluacion_temporal(
        repo,
        reloj,
        tiempos_objetivo_desde_config(config.tiempos_objetivo),
        referencia=corte_12,
    )
    _, at_noon = repo.listar_alertas(tipo="saturacion", limit=100)
    after_noon = [a.emitida_en for a in at_noon if a.emitida_en > corte_12]
    assert after_noon == []

    config2, repo2, reloj2 = _setup(tmp_path, "satday.db")
    last = stamps[-1]
    cargar_jsonl(DATASET, repo2, reloj2, corte=last)
    objetivos = tiempos_objetivo_desde_config(config2.tiempos_objetivo)
    for stamp in stamps:
        ejecutar_evaluacion_temporal(repo2, RelojFijo(stamp), objetivos, referencia=stamp)
    _, day_alerts = repo2.listar_alertas(tipo="saturacion", limit=100)
    emitidas = {a.emitida_en.strftime("%Y-%m-%dT%H:%M") for a in day_alerts}
    expected = set(dia["alertas_saturacion_a_lo_largo_del_dia"])
    assert expected <= emitidas
