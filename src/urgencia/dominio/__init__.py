"""Pure domain layer (zero framework or I/O dependencies)."""

from urgencia.dominio.estados import aplicar_evento
from urgencia.dominio.evaluacion import evaluar_estado_temporal
from urgencia.dominio.modelos import (
    AlertaDominio,
    AlertaPersistida,
    CambioEstadoDominio,
    EntradaCola,
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    EventoDominio,
    MotivoRechazo,
    ResultadoEvaluacionTemporal,
    ResultadoTransicion,
    TiemposObjetivo,
    TipoEvento,
)
from urgencia.dominio.reglas import (
    calcular_categoria_efectiva,
    calcular_espera_min,
    clave_asignacion_box,
    contar_c3_efectivos,
    formatear_motivo_escalamiento,
    ordenar_cola,
)

__all__ = [
    "AlertaDominio",
    "AlertaPersistida",
    "CambioEstadoDominio",
    "EntradaCola",
    "EpisodioPaciente",
    "EstadoBox",
    "EstadoEpisodio",
    "EventoDominio",
    "MotivoRechazo",
    "ResultadoEvaluacionTemporal",
    "ResultadoTransicion",
    "TiemposObjetivo",
    "TipoEvento",
    "aplicar_evento",
    "calcular_categoria_efectiva",
    "calcular_espera_min",
    "clave_asignacion_box",
    "contar_c3_efectivos",
    "evaluar_estado_temporal",
    "formatear_motivo_escalamiento",
    "ordenar_cola",
]
