"""Autonomous single-cycle temporal evaluation runner (HU-09)."""

import json
import logging
import time
from datetime import datetime

from urgencia.aplicacion.consultar_cola import tiempos_objetivo_desde_config
from urgencia.aplicacion.evaluacion_temporal import (
    ResultadoEvaluacionOperativa,
    ejecutar_evaluacion_temporal,
)
from urgencia.config import UrgenciaConfig
from urgencia.dominio.puertos import Reloj
from urgencia.infraestructura.persistencia.repositorio import RepositorioSQLite

_LOGGER = logging.getLogger("urgencia.aplicacion.planificador_temporal")


def ejecutar_ciclo_temporal(
    config: UrgenciaConfig,
    reloj: Reloj,
    *,
    referencia: datetime | None = None,
) -> ResultadoEvaluacionOperativa | None:
    """Execute one temporal evaluation cycle, isolating recoverable errors.

    Returns the evaluation summary on success, or None when an error occurs
    so periodic callers can log and continue to the next scheduled tick.
    """
    inicio_ns = time.perf_counter_ns()
    repo = RepositorioSQLite(config.URGENCIA_BD)
    tiempos_objetivo = tiempos_objetivo_desde_config(config.tiempos_objetivo)
    try:
        return ejecutar_evaluacion_temporal(
            repo,
            reloj,
            tiempos_objetivo,
            umbral_saturacion_c3=config.SATURACION_UMBRAL_C3,
            ventana_saturacion_min=config.SATURACION_VENTANA_MIN,
            referencia=referencia,
        )
    except Exception as exc:
        duracion_ms = round((time.perf_counter_ns() - inicio_ns) / 1_000_000, 2)
        _LOGGER.error(
            json.dumps(
                {
                    "componente": "aplicacion",
                    "operacion": "planificador_temporal",
                    "resultado": "error",
                    "error": str(exc),
                    "tipo_error": type(exc).__name__,
                    "duracion_ms": duracion_ms,
                },
                ensure_ascii=False,
            )
        )
        return None
