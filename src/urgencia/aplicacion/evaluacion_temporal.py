"""Application use case for event-independent temporal evaluation."""

from dataclasses import dataclass
from datetime import datetime

from urgencia.dominio.evaluacion import evaluar_estado_temporal
from urgencia.dominio.modelos import TiemposObjetivo
from urgencia.dominio.puertos import Reloj, Repositorio


@dataclass(frozen=True, slots=True)
class ResultadoEvaluacionOperativa:
    """Summary of an operational temporal evaluation cycle."""

    referencia: datetime
    escalamientos: int
    alertas_excedido: int
    saturacion_emitida: bool


def ejecutar_evaluacion_temporal(
    repositorio: Repositorio,
    reloj: Reloj,
    tiempos_objetivo: TiemposObjetivo,
    *,
    umbral_saturacion_c3: int = 5,
    ventana_saturacion_min: int = 60,
    referencia: datetime | None = None,
) -> ResultadoEvaluacionOperativa:
    """Evaluate waiting episodes against operational time and persist changes atomically."""
    momento_ref = referencia if referencia is not None else reloj.ahora()

    def _en_transaccion(tx: Repositorio) -> ResultadoEvaluacionOperativa:
        episodios = tx.listar_episodios_en_cola()
        ya_alertados = tx.listar_claves_alerta_excedido()
        ultima_saturacion = tx.obtener_ultima_saturacion_en()

        resultado = evaluar_estado_temporal(
            episodios,
            momento_ref,
            tiempos_objetivo,
            episodios_con_alerta_excedido=ya_alertados,
            ultima_saturacion_en=ultima_saturacion,
            umbral_saturacion_c3=umbral_saturacion_c3,
            ventana_saturacion_min=ventana_saturacion_min,
        )
        tx.registrar_evaluacion_temporal(resultado)

        return ResultadoEvaluacionOperativa(
            referencia=momento_ref,
            escalamientos=len(resultado.cambios_escalamiento),
            alertas_excedido=len(resultado.alertas_tiempo_excedido),
            saturacion_emitida=resultado.alerta_saturacion is not None,
        )

    return repositorio.ejecutar_en_transaccion(_en_transaccion)
