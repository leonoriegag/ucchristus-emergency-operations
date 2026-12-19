"""Pure reference-time evaluation for SLA breaches, escalations, and C3 saturation."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timedelta

from urgencia.dominio.modelos import (
    AlertaDominio,
    CambioEstadoDominio,
    EpisodioPaciente,
    EstadoEpisodio,
    ResultadoEvaluacionTemporal,
    TiemposObjetivo,
)
from urgencia.dominio.reglas import (
    CATEGORIAS_ESCALABLES,
    calcular_espera_min,
    contar_c3_efectivos,
    formatear_motivo_escalamiento,
)


def evaluar_estado_temporal(
    episodios: Iterable[EpisodioPaciente],
    referencia: datetime,
    tiempos_objetivo: TiemposObjetivo,
    *,
    episodios_con_alerta_excedido: set[tuple[str, int]] | None = None,
    ultima_saturacion_en: datetime | None = None,
    umbral_saturacion_c3: int = 5,
    ventana_saturacion_min: int = 60,
    causa_id: str | None = None,
) -> ResultadoEvaluacionTemporal:
    """Evaluate waiting episodes at referencia without mutating inputs or reading wall clock."""
    if referencia.tzinfo is not None:
        raise ValueError("referencia must be a naive local datetime")
    if umbral_saturacion_c3 < 1:
        raise ValueError("umbral_saturacion_c3 must be >= 1")
    if ventana_saturacion_min < 1:
        raise ValueError("ventana_saturacion_min must be >= 1")

    ya_alertados = episodios_con_alerta_excedido or set()
    ref_iso = referencia.isoformat(timespec="minutes")
    causa_ref = causa_id or ref_iso

    episodios_actualizados: list[EpisodioPaciente] = []
    episodios_escalados: list[EpisodioPaciente] = []
    cambios_escalamiento: list[CambioEstadoDominio] = []
    alertas_excedido: list[AlertaDominio] = []

    for ep in episodios:
        if ep.estado is not EstadoEpisodio.EN_COLA:
            continue
        if ep.categoria is None or ep.triage_en is None:
            continue

        objetivo_min = tiempos_objetivo.para_categoria(ep.categoria)
        espera_delta = referencia - ep.triage_en
        espera_min = calcular_espera_min(ep.triage_en, referencia)

        if (
            espera_delta > timedelta(minutes=objetivo_min)
            and (ep.paciente_id, ep.episodio) not in ya_alertados
        ):
            desde_en = ep.triage_en + timedelta(minutes=objetivo_min)
            alertas_excedido.append(
                AlertaDominio(
                    tipo="tiempo_excedido",
                    emitida_en=referencia,
                    desde_en=desde_en,
                    clave_dedup=f"tiempo_excedido:{ep.paciente_id}:{ep.episodio}",
                    paciente_id=ep.paciente_id,
                    episodio=ep.episodio,
                    datos={
                        "categoria": ep.categoria,
                        "objetivo_min": objetivo_min,
                        "espera_min": espera_min,
                    },
                )
            )

        ep_vigente = ep
        if (
            ep.escalada_a is None
            and ep.categoria in CATEGORIAS_ESCALABLES
            and espera_delta > timedelta(minutes=2 * objetivo_min)
        ):
            destino = ep.categoria - 1
            motivo = formatear_motivo_escalamiento(ep.categoria, destino, espera_min, objetivo_min)
            ep_vigente = replace(ep, escalada_a=destino)
            episodios_escalados.append(ep_vigente)
            cambios_escalamiento.append(
                CambioEstadoDominio(
                    paciente_id=ep.paciente_id,
                    episodio=ep.episodio,
                    tipo="escalamiento",
                    desde=f"C{ep.categoria}",
                    hasta=f"C{destino}",
                    ocurrido_en=ep.triage_en + timedelta(minutes=2 * objetivo_min),
                    registrado_en=referencia,
                    causa_tipo="tiempo",
                    causa_id=causa_ref,
                    detalle=motivo,
                )
            )

        episodios_actualizados.append(ep_vigente)

    cantidad_c3 = contar_c3_efectivos(episodios_actualizados, referencia, tiempos_objetivo)
    alerta_saturacion: AlertaDominio | None = None
    en_ventana = (
        ultima_saturacion_en is not None
        and (referencia - ultima_saturacion_en) < timedelta(minutes=ventana_saturacion_min)
    )
    if cantidad_c3 >= umbral_saturacion_c3 and not en_ventana:
        alerta_saturacion = AlertaDominio(
            tipo="saturacion",
            emitida_en=referencia,
            desde_en=referencia,
            clave_dedup=f"saturacion:{ref_iso}",
            datos={"cantidad_c3": cantidad_c3, "umbral": umbral_saturacion_c3},
        )

    return ResultadoEvaluacionTemporal(
        episodios_escalados=tuple(episodios_escalados),
        cambios_escalamiento=tuple(cambios_escalamiento),
        alertas_tiempo_excedido=tuple(alertas_excedido),
        alerta_saturacion=alerta_saturacion,
    )
