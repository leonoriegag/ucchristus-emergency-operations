"""SQLite repository adapter implementing the Repositorio port."""

import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from urgencia.dominio.puertos import Repositorio
from urgencia.infraestructura.persistencia.bd import abrir_conexion, transaccion_escritura

T = TypeVar("T")


class RepositorioSQLite:
    """SQLite-backed Repositorio using WAL mode and BEGIN IMMEDIATE transactions."""

    def __init__(self, db_path: Path, _conn: sqlite3.Connection | None = None) -> None:
        self._db_path = db_path
        self._conn = _conn

    def ejecutar_en_transaccion(self, fn: Callable[[Repositorio], T]) -> T:
        """Execute callback inside a BEGIN IMMEDIATE transaction."""
        if self._conn is not None:
            return fn(self)
        with abrir_conexion(self._db_path) as conn, transaccion_escritura(conn):
            tx_repo = RepositorioSQLite(self._db_path, _conn=conn)
            return fn(tx_repo)

    def obtener_reloj_dominio(self) -> datetime | None:
        """Read sistema.reloj_de_dominio from SQLite."""
        if self._conn is not None:
            return self._read_reloj(self._conn)
        with abrir_conexion(self._db_path) as conn:
            return self._read_reloj(conn)

    def actualizar_reloj_dominio(self, momento: datetime) -> None:
        """Persist sistema.reloj_de_dominio in YYYY-MM-DDTHH:MM format."""
        valor = momento.strftime("%Y-%m-%dT%H:%M")
        if self._conn is not None:
            self._conn.execute("UPDATE sistema SET reloj_de_dominio = ? WHERE id = 1;", (valor,))
            return
        with abrir_conexion(self._db_path) as conn, transaccion_escritura(conn):
            conn.execute("UPDATE sistema SET reloj_de_dominio = ? WHERE id = 1;", (valor,))

    @staticmethod
    def _read_reloj(conn: sqlite3.Connection) -> datetime | None:
        row = conn.execute("SELECT reloj_de_dominio FROM sistema WHERE id = 1;").fetchone()
        if row is None or row["reloj_de_dominio"] is None:
            return None
        return datetime.fromisoformat(str(row["reloj_de_dominio"]))
