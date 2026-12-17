"""Pure clinical prioritization, wait-target, escalation, and saturation rules."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timedelta

from urgencia.dominio.modelos import (
    EntradaCola,
    EpisodioPaciente,
    EstadoEpisodio,
    TiemposObjetivo,
)

CATEGORIAS_ESCALABLES = frozenset({3, 4, 5})


def clave_asignacion_box(paciente_id: str, triage_event_id: str) -> str:
    """Build the deterministic bed-assignment idempotency key for an episode."""
    return f"box:{paciente_id}:{triage_event_id}"


def calcular_espera_min(triage_en: datetime, referencia: datetime) -> int:
    """Compute elapsed whole minutes from triage_en to referencia."""
    if triage_en.tzinfo is not None or referencia.tzinfo is not None:
        raise ValueError("Timestamps must be naive local datetimes")
    delta = referencia - triage_en
    return int(delta.total_seconds() // 60)


def formatear_motivo_escalamiento(
    origen: int,
    destino: int,
    espera_min: int,
    objetivo_min: int,
) -> str:
    """Format the contract-bound escalation reason string."""
    return f"escalada de C{origen} a C{destino}: espera {espera_min} min > 2 x {objetivo_min} min"


def calcular_categoria_efectiva(
    episodio: EpisodioPaciente,
    referencia: datetime,
    tiempos_objetivo: TiemposObjetivo,
) -> tuple[int, bool, str | None]:
    """Return (effective_category, escalated, reason) for an EN_COLA episode."""
    if episodio.categoria is None or episodio.triage_en is None:
        raise ValueError(f"Episode {episodio.paciente_id}#{episodio.episodio} lacks triage data")

    base = episodio.categoria
    objetivo_min = tiempos_objetivo.para_categoria(base)
    espera_min = calcular_espera_min(episodio.triage_en, referencia)

    if episodio.escalada_a is not None:
        return (
            episodio.escalada_a,
            True,
            formatear_motivo_escalamiento(base, episodio.escalada_a, espera_min, objetivo_min),
        )

    if base in CATEGORIAS_ESCALABLES and (referencia - episodio.triage_en) > timedelta(
        minutes=2 * objetivo_min
    ):
        destino = base - 1
        return (
            destino,
            True,
            formatear_motivo_escalamiento(base, destino, espera_min, objetivo_min),
        )

    return base, False, None


def ordenar_cola(
    episodios: Iterable[EpisodioPaciente],
    referencia: datetime,
    tiempos_objetivo: TiemposObjetivo,
) -> list[EntradaCola]:
    """Filter EN_COLA episodes and sort by effective category, wait time, and paciente_id."""
    candidatos: list[tuple[int, int, str, EntradaCola]] = []
    for ep in episodios:
        if ep.estado is not EstadoEpisodio.EN_COLA:
            continue
        if ep.categoria is None or ep.triage_en is None:
            continue

        espera_min = calcular_espera_min(ep.triage_en, referencia)
        objetivo_min = tiempos_objetivo.para_categoria(ep.categoria)
        excedido = (referencia - ep.triage_en) > timedelta(minutes=objetivo_min)
        exceso_min = max(0, espera_min - objetivo_min) if excedido else 0
        cat_efectiva, escalada, motivo = calcular_categoria_efectiva(
            ep, referencia, tiempos_objetivo
        )

        entrada = EntradaCola(
            posicion=0,
            paciente_id=ep.paciente_id,
            episodio=ep.episodio,
            categoria_base=ep.categoria,
            categoria_efectiva=cat_efectiva,
            escalada=escalada,
            espera_min=espera_min,
            excedido=excedido,
            exceso_min=exceso_min,
            motivo=motivo,
            estado_box=ep.estado_box,
            box=ep.box,
        )
        candidatos.append((cat_efectiva, -espera_min, ep.paciente_id, entrada))

    candidatos.sort(key=lambda item: (item[0], item[1], item[2]))
    return [replace(item[3], posicion=idx) for idx, item in enumerate(candidatos, start=1)]


def contar_c3_efectivos(
    episodios: Iterable[EpisodioPaciente],
    referencia: datetime,
    tiempos_objetivo: TiemposObjetivo,
) -> int:
    """Count EN_COLA episodes whose effective category at referencia is C3."""
    total = 0
    for ep in episodios:
        if ep.estado is not EstadoEpisodio.EN_COLA:
            continue
        if ep.categoria is None or ep.triage_en is None:
            continue
        cat_efectiva, _, _ = calcular_categoria_efectiva(ep, referencia, tiempos_objetivo)
        if cat_efectiva == 3:
            total += 1
    return total
