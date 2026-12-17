"""SQLite connection, transaction, and versioned migration management."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

MIGRACIONES_DIR = Path(__file__).resolve().parent / "migraciones"
_MIGRATION_FILENAME_RE = re.compile(r"^(\d+)_.*\.sql$")


def _iter_sql_statements(sql_text: str) -> Iterator[str]:
    """Yield complete SQL statements from a migration script without implicit commits."""
    buffer: list[str] = []
    for line in sql_text.splitlines(keepends=True):
        stripped = line.strip()
        if not buffer and (not stripped or stripped.startswith("--")):
            continue
        buffer.append(line)
        candidate = "".join(buffer)
        if sqlite3.complete_statement(candidate):
            statement = candidate.strip()
            if statement:
                yield statement
            buffer.clear()
    trailing = "".join(buffer).strip()
    if trailing:
        yield trailing


def _discover_migrations(migraciones_dir: Path) -> list[tuple[int, Path]]:
    """Return sorted (version, path) pairs for numbered .sql migration files."""
    if not migraciones_dir.is_dir():
        return []
    discovered: list[tuple[int, Path]] = []
    for entry in sorted(migraciones_dir.iterdir()):
        if not entry.is_file():
            continue
        match = _MIGRATION_FILENAME_RE.match(entry.name)
        if match:
            discovered.append((int(match.group(1)), entry))
    discovered.sort(key=lambda item: item[0])
    return discovered


@contextmanager
def abrir_conexion(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open a configured SQLite connection with WAL mode, foreign keys, and busy timeout."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, isolation_level=None, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        yield conn
    finally:
        conn.close()


@contextmanager
def transaccion_escritura(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Execute a write block inside an explicit BEGIN IMMEDIATE transaction."""
    conn.execute("BEGIN IMMEDIATE;")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK;")
        raise
    else:
        conn.execute("COMMIT;")


def obtener_version_esquema(db_path: Path) -> int:
    """Return the current SQLite PRAGMA user_version for the given database."""
    with abrir_conexion(db_path) as conn:
        row = conn.execute("PRAGMA user_version;").fetchone()
        return int(row[0]) if row is not None else 0


def aplicar_migraciones(
    db_path: Path,
    migraciones_dir: Path = MIGRACIONES_DIR,
) -> int:
    """Apply all pending numbered SQL migrations atomically and return the resulting version."""
    migrations = _discover_migrations(migraciones_dir)
    with abrir_conexion(db_path) as conn:
        row = conn.execute("PRAGMA user_version;").fetchone()
        current_version = int(row[0]) if row is not None else 0

        for version, sql_path in migrations:
            if version <= current_version:
                continue
            sql_text = sql_path.read_text(encoding="utf-8")
            with transaccion_escritura(conn):
                for statement in _iter_sql_statements(sql_text):
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {int(version)};")
            current_version = version

        return current_version
