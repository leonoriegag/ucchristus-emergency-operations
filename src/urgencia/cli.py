"""CLI entrypoints for the Emergency Triage Service."""

import argparse
import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import uvicorn

from urgencia.api.app import create_app
from urgencia.aplicacion.cargar_jsonl import cargar_jsonl
from urgencia.aplicacion.planificador_temporal import ejecutar_ciclo_temporal
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite
from urgencia.infraestructura.reloj import RelojSistema

_FORMATO_FECHA = "%Y-%m-%dT%H:%M"


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for urgencia."""
    parser = argparse.ArgumentParser(
        prog="urgencia",
        description="Emergency Triage & Bed Assignment Service CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    servir_parser = subparsers.add_parser("servir", help="Start the HTTP API server")
    servir_parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    servir_parser.add_argument("--port", type=int, default=8000, help="Bind port")

    evaluar_parser = subparsers.add_parser(
        "evaluar", help="Run a single temporal evaluation cycle"
    )
    evaluar_parser.add_argument(
        "--referencia",
        default=None,
        help="Naive operational corte YYYY-MM-DDTHH:MM (default: Reloj.ahora())",
    )

    cargar_parser = subparsers.add_parser("cargar", help="Load a UTF-8 JSONL event file")
    cargar_parser.add_argument("jsonl", type=Path, help="Path to the JSONL file")
    cargar_parser.add_argument(
        "--corte",
        default=None,
        help="Skip lines whose fecha_hora is after this naive timestamp",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute the urgencia CLI command."""
    args = build_parser().parse_args(argv)
    if args.command == "servir":
        config = UrgenciaConfig()
        app = create_app(config)
        uvicorn.run(app, host=args.host, port=args.port)
        return 0
    if args.command == "evaluar":
        try:
            referencia = _parse_naive(args.referencia)
        except ValueError:
            return 1
        config = UrgenciaConfig()
        aplicar_migraciones(config.URGENCIA_BD)
        resultado = ejecutar_ciclo_temporal(config, RelojSistema(), referencia=referencia)
        return 0 if resultado is not None else 1
    if args.command == "cargar":
        try:
            corte = _parse_naive(args.corte)
        except ValueError:
            return 1
        config = UrgenciaConfig()
        aplicar_migraciones(config.URGENCIA_BD)
        try:
            resumen = cargar_jsonl(
                args.jsonl,
                RepositorioSQLite(config.URGENCIA_BD),
                RelojSistema(),
                corte=corte,
            )
        except OSError:
            return 1
        print(
            json.dumps(
                {
                    "recibidos": resumen.recibidos,
                    "aceptados": resumen.aceptados,
                    "duplicados": resumen.duplicados,
                    "rechazados": [
                        {"event_id": item.event_id, "motivo_codigo": item.motivo_codigo}
                        for item in resumen.rechazados
                    ],
                },
                ensure_ascii=False,
            )
        )
        return 0
    return 1


def _parse_naive(raw: str | None) -> datetime | None:
    if raw is None:
        return None
    return datetime.strptime(raw, _FORMATO_FECHA)
