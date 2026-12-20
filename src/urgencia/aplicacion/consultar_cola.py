"""Application use case for read-only prioritized queue queries."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from urgencia.dominio.modelos import EpisodioPaciente, TiemposObjetivo
from urgencia.dominio.puertos import Reloj, Repositorio
from urgencia.dominio.reglas import ordenar_cola

_LOGGER = logging.getLogger("urgencia.aplicacion.consultar_cola")
_FORMATO_FECHA = "%Y-%m-%dT%H:%M"


class ErrorReferenciaInvalida(Exception):
    """Raised when the provided referencia query timestamp is malformed."""

    def __init__(self, mensaje: str, detalles: dict[str, Any] | None = None) -> None:
        super().__init__(mensaje)
        self.codigo = "payload_invalido"
        self.mensaje = mensaje
        self.detalles = detalles or {}


class ErrorReferenciaPasada(Exception):
    """Raised when referencia is earlier than the persisted domain clock."""

    def __init__(self, referencia: datetime, reloj_dominio: datetime) -> None:
        ref_str = referencia.strftime(_FORMATO_FECHA)
        dom_str = reloj_dominio.strftime(_FORMATO_FECHA)
        mensaje = f"Reference timestamp {ref_str} is earlier than domain clock {dom_str}"
        super().__init__(mensaje)
        self.codigo = "referencia_pasada"
        self.mensaje = mensaje
        self.detalles = {
            "referencia": ref_str,
            "reloj_de_dominio": dom_str,
        }


@dataclass(frozen=True, slots=True)
class ItemColaDetalle:
    """Enriched prioritized queue item aligned with the GET /cola API contract."""

    posicion: int
    paciente_id: str
    categoria: int
    categoria_efectiva: int
    escalada: bool
    motivo: str | None
    triage_en: str
    espera_min: int
    tiempo_objetivo_min: int
    excedido: bool
    exceso_min: int
    estado_box: str
    box: str | None


@dataclass(frozen=True, slots=True)
class ResultadoCola:
    """Read-only prioritized queue query result."""

    referencia: str
    total: int
    cola: list[ItemColaDetalle] = field(default_factory=list)


def tiempos_objetivo_desde_config(raw: dict[str, int]) -> TiemposObjetivo:
    """Convert configuration category mapping ('1'/'C1' -> minutes) into TiemposObjetivo."""
    if not raw:
        return TiemposObjetivo()
    objetivos: dict[int, int] = {}
    for key, minutes in raw.items():
        cleaned = str(key).strip().upper()
        if cleaned.startswith("C"):
            cleaned = cleaned[1:]
        objetivos[int(cleaned)] = int(minutes)
    return TiemposObjetivo(objetivos=objetivos)


def _parsear_referencia(referencia: str | datetime) -> datetime:
    if isinstance(referencia, datetime):
        if referencia.tzinfo is not None:
            raise ErrorReferenciaInvalida(
                "referencia must be a naive local datetime without timezone"
            )
        return referencia.replace(second=0, microsecond=0)

    if not isinstance(referencia, str) or not referencia.strip():
        raise ErrorReferenciaInvalida(
            "referencia must be formatted as YYYY-MM-DDTHH:MM",
            {"referencia": referencia},
        )
    raw = referencia.strip()
    if len(raw) != 16:
        raise ErrorReferenciaInvalida(
            "referencia must be formatted as YYYY-MM-DDTHH:MM",
            {"referencia": referencia},
        )
    try:
        return datetime.strptime(raw, _FORMATO_FECHA)
    except ValueError as exc:
        raise ErrorReferenciaInvalida(
            "referencia must be formatted as YYYY-MM-DDTHH:MM",
            {"referencia": referencia},
        ) from exc


def _resolver_referencia(
    referencia: str | datetime | None,
    reloj: Reloj,
    reloj_dominio: datetime | None,
) -> datetime:
    if referencia is not None:
        momento = _parsear_referencia(referencia)
        if reloj_dominio is not None and momento < reloj_dominio:
            raise ErrorReferenciaPasada(momento, reloj_dominio)
        return momento

    ahora_op = reloj.ahora().replace(second=0, microsecond=0)
    if reloj_dominio is not None and reloj_dominio > ahora_op:
        return reloj_dominio
    return ahora_op


def consultar_cola(
    repositorio: Repositorio,
    reloj: Reloj,
    tiempos_objetivo: TiemposObjetivo,
    referencia: str | datetime | None = None,
) -> ResultadoCola:
    """Query the prioritized EN_COLA waiting list strictly in read-only mode."""
    inicio_ns = time.perf_counter_ns()
    reloj_dominio = repositorio.obtener_reloj_dominio()
    momento_ref = _resolver_referencia(referencia, reloj, reloj_dominio)
    ref_str = momento_ref.strftime(_FORMATO_FECHA)

    episodios = repositorio.listar_episodios_en_cola()
    por_clave: dict[tuple[str, int], EpisodioPaciente] = {
        (ep.paciente_id, ep.episodio): ep for ep in episodios
    }

    entradas = ordenar_cola(episodios, momento_ref, tiempos_objetivo)
    items: list[ItemColaDetalle] = []
    for entrada in entradas:
        ep = por_clave[(entrada.paciente_id, entrada.episodio)]
        if ep.triage_en is None:
            continue
        items.append(
            ItemColaDetalle(
                posicion=entrada.posicion,
                paciente_id=entrada.paciente_id,
                categoria=entrada.categoria_base,
                categoria_efectiva=entrada.categoria_efectiva,
                escalada=entrada.escalada,
                motivo=entrada.motivo,
                triage_en=ep.triage_en.strftime(_FORMATO_FECHA),
                espera_min=entrada.espera_min,
                tiempo_objetivo_min=tiempos_objetivo.para_categoria(entrada.categoria_base),
                excedido=entrada.excedido,
                exceso_min=entrada.exceso_min,
                estado_box=entrada.estado_box.value,
                box=entrada.box,
            )
        )

    duracion_ms = round((time.perf_counter_ns() - inicio_ns) / 1_000_000, 2)
    _LOGGER.info(
        json.dumps(
            {
                "componente": "aplicacion",
                "operacion": "consultar_cola",
                "referencia": ref_str,
                "total": len(items),
                "duracion_ms": duracion_ms,
            },
            ensure_ascii=False,
        )
    )
    return ResultadoCola(referencia=ref_str, total=len(items), cola=items)
