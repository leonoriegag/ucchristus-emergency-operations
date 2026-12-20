"""CLI entrypoints for the Emergency Triage Service."""

import argparse
from collections.abc import Sequence

import uvicorn

from urgencia.api.app import create_app
from urgencia.aplicacion.planificador_temporal import ejecutar_ciclo_temporal
from urgencia.config import UrgenciaConfig
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.reloj import RelojSistema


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

    subparsers.add_parser("evaluar", help="Run a single temporal evaluation cycle")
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
        config = UrgenciaConfig()
        aplicar_migraciones(config.URGENCIA_BD)
        resultado = ejecutar_ciclo_temporal(config, RelojSistema())
        return 0 if resultado is not None else 1
    return 1
