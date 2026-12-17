"""Deterministic in-memory test doubles for Reloj, Repositorio, and ConectorCamas."""

from collections.abc import Callable
from copy import deepcopy
from datetime import datetime, timedelta
from typing import TypeVar

from urgencia.dominio.puertos import (
    AsignacionExterna,
    EstadoIntentoCamas,
    Repositorio,
    ResultadoAsignacionCamas,
)

T = TypeVar("T")


class RelojFijo:
    """Deterministic controllable clock double."""

    def __init__(self, inicial: datetime) -> None:
        self._ahora = inicial

    def ahora(self) -> datetime:
        """Return the current fixed datetime."""
        return self._ahora

    def avanzar(self, delta: timedelta) -> datetime:
        """Advance the fixed clock by the given timedelta."""
        self._ahora = self._ahora + delta
        return self._ahora


class RepositorioEnMemoria:
    """In-memory Repositorio double with snapshot rollback on transaction failure."""

    def __init__(self) -> None:
        self._reloj_dominio: datetime | None = None

    def ejecutar_en_transaccion(self, fn: Callable[[Repositorio], T]) -> T:
        """Execute callback atomically, rolling back state on exception."""
        snapshot = deepcopy(self._reloj_dominio)
        try:
            return fn(self)
        except BaseException:
            self._reloj_dominio = snapshot
            raise

    def obtener_reloj_dominio(self) -> datetime | None:
        """Return the stored domain clock timestamp."""
        return self._reloj_dominio

    def actualizar_reloj_dominio(self, momento: datetime) -> None:
        """Update the stored domain clock timestamp (minute precision, matching SQLite)."""
        self._reloj_dominio = momento.replace(second=0, microsecond=0)


class ConectorCamasFalso:
    """Scriptable ConectorCamas double supporting scripted outcomes and idempotency."""

    def __init__(
        self,
        guion: list[ResultadoAsignacionCamas] | None = None,
    ) -> None:
        self._guion = list(guion or [])
        self._asignaciones: dict[str, AsignacionExterna] = {}
        self.llamadas: list[tuple[str, str]] = []

    def asignar_box(self, paciente_id: str, clave: str) -> ResultadoAsignacionCamas:
        """Return the next scripted outcome, or default idempotent OK."""
        self.llamadas.append((paciente_id, clave))
        if self._guion:
            resultado = self._guion.pop(0)
            if resultado.estado == EstadoIntentoCamas.OK and resultado.box:
                self._asignaciones[clave] = AsignacionExterna(
                    clave=clave,
                    paciente_id=paciente_id,
                    box=resultado.box,
                )
            return resultado

        if clave in self._asignaciones:
            previo = self._asignaciones[clave]
            return ResultadoAsignacionCamas(
                estado=EstadoIntentoCamas.OK,
                paciente_id=previo.paciente_id,
                clave=clave,
                box=previo.box,
                codigo_http=200,
                latencia_ms=1,
            )

        box = f"BOX-{len(self._asignaciones) + 1}"
        self._asignaciones[clave] = AsignacionExterna(
            clave=clave,
            paciente_id=paciente_id,
            box=box,
        )
        return ResultadoAsignacionCamas(
            estado=EstadoIntentoCamas.OK,
            paciente_id=paciente_id,
            clave=clave,
            box=box,
            codigo_http=200,
            latencia_ms=1,
        )

    def consultar_estado(self) -> list[AsignacionExterna]:
        """Return all recorded fake assignments."""
        return list(self._asignaciones.values())
