"""In-memory box assignment for the simulated bed system."""

import random
import threading
from collections.abc import Callable
from dataclasses import dataclass

from simulador_camas.config import SimuladorConfig


@dataclass(frozen=True)
class ResultadoAsignacionSimulada:
    """Outcome of one POST /asignar attempt."""

    codigo_http: int
    paciente_id: str
    clave: str
    box: str | None
    resultado: str
    espera_seg: float


class ControlInvalido(Exception):
    """Raised when a POST /control field is below its minimum."""


class ServicioCamas:
    """Process-local pool, clave store, seed, and test-control overrides."""

    def __init__(
        self,
        config: SimuladorConfig,
        dormir: Callable[[float], None] | None = None,
    ) -> None:
        self._config = config
        self._dormir = dormir if dormir is not None else _dormir_real
        self._lock = threading.Lock()
        semilla = config.SEMILLA
        self._rng = random.Random(semilla) if semilla is not None else random.Random()
        self._asignaciones: dict[str, dict[str, str]] = {}
        self._siguiente = 0
        self._fallos_restantes = 0
        self._retardo_seg: float | None = None

    def asignar(self, paciente_id: str, clave: str) -> ResultadoAsignacionSimulada:
        """Assign a box or return the stored one. Sleep happens outside the lock."""
        with self._lock:
            almacenada = self._asignaciones.get(clave)
            if almacenada is not None:
                return ResultadoAsignacionSimulada(
                    codigo_http=200,
                    paciente_id=almacenada["paciente_id"],
                    clave=clave,
                    box=almacenada["box"],
                    resultado="idempotente",
                    espera_seg=0.0,
                )
            fallo, espera = self._planificar_intento()
            if not fallo:
                indice = (self._siguiente % self._config.CANTIDAD_BOXES) + 1
                self._siguiente += 1
                box = f"BOX-{indice}"
                self._asignaciones[clave] = {
                    "clave": clave,
                    "paciente_id": paciente_id,
                    "box": box,
                }
            else:
                box = None

        self._dormir(espera)
        if fallo:
            return ResultadoAsignacionSimulada(
                codigo_http=503,
                paciente_id=paciente_id,
                clave=clave,
                box=None,
                resultado="http_503",
                espera_seg=espera,
            )
        return ResultadoAsignacionSimulada(
            codigo_http=200,
            paciente_id=paciente_id,
            clave=clave,
            box=box,
            resultado="ok",
            espera_seg=espera,
        )

    def listar_asignaciones(self) -> list[dict[str, str]]:
        """Return successful assignments in storage order."""
        with self._lock:
            return [dict(fila) for fila in self._asignaciones.values()]

    def aplicar_control(
        self,
        *,
        campos: set[str],
        fallos_consecutivos: int | None = None,
        retardo_seg: float | None = None,
    ) -> dict[str, int | float | None]:
        """Apply only the control fields whose keys were present."""
        with self._lock:
            if "fallos_consecutivos" in campos:
                if not _es_no_negativo(fallos_consecutivos):
                    raise ControlInvalido
                self._fallos_restantes = int(fallos_consecutivos)
            if "retardo_seg" in campos:
                if retardo_seg is not None and not _es_no_negativo(retardo_seg):
                    raise ControlInvalido
                self._retardo_seg = None if retardo_seg is None else float(retardo_seg)
            return {
                "fallos_consecutivos": self._fallos_restantes,
                "retardo_seg": self._retardo_seg,
            }

    def _planificar_intento(self) -> tuple[bool, float]:
        if self._fallos_restantes > 0:
            self._fallos_restantes -= 1
            bruto = 0.0 if self._retardo_seg is None else self._retardo_seg
            return True, self._espera_efectiva(bruto)
        if self._retardo_seg is not None:
            return False, self._espera_efectiva(self._retardo_seg)
        fallo = self._rng.random() < self._config.PROB_FALLO
        bruto = self._rng.uniform(0.0, self._config.LATENCIA_MAX_SEG)
        return fallo, self._espera_efectiva(bruto)

    def _espera_efectiva(self, segundos: float) -> float:
        if self._config.MODO_RAPIDO:
            return segundos / 10.0
        return segundos


def _es_no_negativo(valor: object) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and valor >= 0


def _dormir_real(segundos: float) -> None:
    import time

    time.sleep(segundos)
