"""Build the challenge delivery zip without secrets, git, caches, or local DBs."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

DIRECTORIOS_OMITIDOS = frozenset(
    {
        ".venv",
        "data",
        ".git",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "lidr-specboot",
        ".cursor",
    }
)
NOMBRES_OMITIDOS = frozenset({".env", "code-audit-report.md"})
NOMBRE_ZIP_DEFECTO = "entrega-uc-christus-urgencia.zip"


def debe_omitir(ruta: Path, *, destino: Path) -> bool:
    """Return True when a file must not enter the delivery archive."""
    if ruta.resolve() == destino.resolve():
        return True
    if DIRECTORIOS_OMITIDOS.intersection(ruta.parts):
        return True
    if ruta.name in NOMBRES_OMITIDOS:
        return True
    return ".db" in ruta.name


def empaquetar(raiz: Path, destino: Path) -> Path:
    """Write a deflated zip of ``raiz`` to ``destino`` and return ``destino``."""
    destino = destino.resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as archivo:
        for archivo_fuente in sorted(raiz.rglob("*")):
            if not archivo_fuente.is_file():
                continue
            if debe_omitir(archivo_fuente, destino=destino):
                continue
            archivo.write(archivo_fuente, archivo_fuente.relative_to(raiz).as_posix())
    return destino


def main(argv: list[str] | None = None) -> int:
    """CLI: zip the current working tree (or ``--raiz``) to ``--salida``."""
    parser = argparse.ArgumentParser(description="Build the challenge delivery zip")
    parser.add_argument(
        "--raiz",
        type=Path,
        default=Path.cwd(),
        help="Repository root to pack (default: cwd)",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=None,
        help=f"Output zip path (default: <raiz>/{NOMBRE_ZIP_DEFECTO})",
    )
    args = parser.parse_args(argv)
    raiz = args.raiz.resolve()
    destino = (args.salida if args.salida is not None else raiz / NOMBRE_ZIP_DEFECTO).resolve()
    empaquetar(raiz, destino)
    print(destino, destino.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
