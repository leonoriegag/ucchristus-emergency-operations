"""CLI entrypoints for the Emergency Triage Service."""

import argparse
from collections.abc import Sequence

import uvicorn

from urgencia.api.app import create_app
from urgencia.config import UrgenciaConfig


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute the urgencia CLI command."""
    args = build_parser().parse_args(argv)
    if args.command == "servir":
        config = UrgenciaConfig()
        app = create_app(config)
        uvicorn.run(app, host=args.host, port=args.port)
        return 0
    return 1
