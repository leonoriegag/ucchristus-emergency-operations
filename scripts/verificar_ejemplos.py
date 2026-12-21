"""Contrast dataset processing with 05_urgencia/ejemplos_aceptacion.json (RT-08)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from urgencia.aplicacion.cargar_jsonl import cargar_jsonl
from urgencia.aplicacion.consultar_cola import consultar_cola, tiempos_objetivo_desde_config
from urgencia.aplicacion.evaluacion_temporal import ejecutar_evaluacion_temporal
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite
from urgencia.infraestructura.reloj import RelojSistema

_FORMATO = "%Y-%m-%dT%H:%M"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verify dataset figures against ejemplos_aceptacion.json",
    )
    parser.add_argument("--jsonl", type=Path, default=Path("05_urgencia/eventos.jsonl"))
    parser.add_argument(
        "--ejemplos",
        type=Path,
        default=Path("05_urgencia/ejemplos_aceptacion.json"),
    )
    parser.add_argument("--bd", type=Path, default=None)
    parser.add_argument("--saturacion-dia", action="store_true")
    return parser.parse_args(argv)


def verificar(
    *,
    jsonl: Path,
    ejemplos_path: Path,
    bd: Path,
    saturacion_dia: bool = False,
) -> int:
    """Return 0 when processing matches the JSON file; 1 on mismatch."""
    ejemplos = json.loads(ejemplos_path.read_text(encoding="utf-8"))
    dia = ejemplos["dia_completo"]
    mismatches: list[str] = []
    aplicar_migraciones(bd)
    config = UrgenciaConfig(URGENCIA_BD=bd)
    repo = RepositorioSQLite(bd)
    reloj = RelojSistema()
    objetivos = tiempos_objetivo_desde_config(config.tiempos_objetivo)

    if saturacion_dia:
        stamps = [datetime.fromisoformat(s) for s in dia["alertas_saturacion_a_lo_largo_del_dia"]]
        cargar_jsonl(jsonl, repo, reloj, corte=stamps[-1])
        for stamp in stamps:
            ejecutar_evaluacion_temporal(repo, reloj, objetivos, referencia=stamp)
        _, alerts = repo.listar_alertas(tipo="saturacion", limit=100)
        emitidas = {a.emitida_en.strftime(_FORMATO) for a in alerts}
        expected = set(dia["alertas_saturacion_a_lo_largo_del_dia"])
        if not expected <= emitidas:
            mismatches.append(f"saturation expected {sorted(expected)} actual {sorted(emitidas)}")
    else:
        corte = datetime.fromisoformat(dia["corte"])
        resumen = cargar_jsonl(jsonl, repo, reloj, corte=corte)
        ejecutar_evaluacion_temporal(repo, reloj, objetivos, referencia=corte)
        if resumen.recibidos != dia["eventos_hasta_el_corte"]:
            mismatches.append(
                f"recibidos expected {dia['eventos_hasta_el_corte']} actual {resumen.recibidos}"
            )
        if resumen.duplicados != dia["duplicados_ignorados"]:
            mismatches.append(
                f"duplicados expected {dia['duplicados_ignorados']} actual {resumen.duplicados}"
            )
        actual_ids = {item.event_id for item in resumen.rechazados}
        expected_ids = set(dia["rechazados"])
        if actual_ids != expected_ids:
            mismatches.append(
                f"rechazados expected {sorted(expected_ids)} actual {sorted(actual_ids)}"
            )
        cola = consultar_cola(repo, reloj, objetivos, referencia=dia["corte"]).cola
        esperada = dia["cola_esperada"]
        if len(cola) != len(esperada):
            mismatches.append(f"cola length expected {len(esperada)} actual {len(cola)}")
        else:
            for actual, exp in zip(cola, esperada, strict=True):
                if (
                    actual.paciente_id != exp["paciente_id"]
                    or actual.categoria_efectiva != exp["categoria_efectiva"]
                    or actual.escalada != exp["escalada"]
                ):
                    mismatches.append(
                        f"cola row expected {exp} actual "
                        f"{actual.paciente_id}/{actual.categoria_efectiva}/{actual.escalada}"
                    )
                    break

    if mismatches:
        print("MISMATCH", file=sys.stderr)
        for row in mismatches:
            print(row, file=sys.stderr)
        return 1
    print("OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    bd = args.bd if args.bd is not None else Path("data/verificar_ejemplos.db")
    try:
        return verificar(
            jsonl=args.jsonl,
            ejemplos_path=args.ejemplos,
            bd=bd,
            saturacion_dia=args.saturacion_dia,
        )
    except (OSError, KeyError, ValueError, json.JSONDecodeError, TypeError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
