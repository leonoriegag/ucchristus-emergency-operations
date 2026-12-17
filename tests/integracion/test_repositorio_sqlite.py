"""Integration tests for RepositorioSQLite and RelojSistema."""

from datetime import datetime
from pathlib import Path

import pytest

from urgencia.dominio.puertos import Reloj, Repositorio
from urgencia.infraestructura.persistencia.bd import aplicar_migraciones
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite
from urgencia.infraestructura.reloj import RelojSistema


def test_should_persist_and_rollback_domain_clock_in_sqlite(tmp_path: Path) -> None:
    """Verify RepositorioSQLite satisfies Repositorio and rolls back failed transactions."""
    db_path = tmp_path / "urgencia_repo.db"
    aplicar_migraciones(db_path)

    repo = RepositorioSQLite(db_path)
    assert isinstance(repo, Repositorio)
    assert repo.obtener_reloj_dominio() is None

    ts = datetime(2026, 12, 17, 11, 5)
    repo.ejecutar_en_transaccion(lambda tx: tx.actualizar_reloj_dominio(ts))
    assert repo.obtener_reloj_dominio() == ts

    with pytest.raises(RuntimeError, match="abort"):
        def _fail(tx: Repositorio) -> None:
            tx.actualizar_reloj_dominio(datetime(2026, 12, 17, 12, 0))
            raise RuntimeError("abort")

        repo.ejecutar_en_transaccion(_fail)

    assert repo.obtener_reloj_dominio() == ts


def test_should_return_naive_local_datetime_from_reloj_sistema() -> None:
    """Verify RelojSistema implements Reloj and returns a naive datetime."""
    reloj = RelojSistema()
    assert isinstance(reloj, Reloj)
    now = reloj.ahora()
    assert isinstance(now, datetime)
    assert now.tzinfo is None
