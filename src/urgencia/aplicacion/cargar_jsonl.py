"""JSONL file ingest use case (HU-01-04)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from urgencia.aplicacion.procesar_evento import procesar_evento_crudo, procesar_evento_dict
from urgencia.dominio.modelos import ResultadoRecepcion
from urgencia.dominio.puertos import Reloj, Repositorio

_FORMATO_FECHA = "%Y-%m-%dT%H:%M"


@dataclass(frozen=True, slots=True)
class ItemRechazadoCarga:
    """Rejected event summary row for CLI JSON output."""

    event_id: str
    motivo_codigo: str | None


@dataclass(frozen=True, slots=True)
class ResultadoCargaJsonl:
    """Computed JSONL load summary."""

    recibidos: int
    aceptados: int
    duplicados: int
    rechazados: list[ItemRechazadoCarga]


def _fecha_hora_linea(payload: dict[str, Any]) -> datetime | None:
    raw = payload.get("fecha_hora")
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return datetime.strptime(raw.strip(), _FORMATO_FECHA)
    except ValueError:
        return None


def cargar_jsonl(
    ruta: Path,
    repositorio: Repositorio,
    reloj: Reloj,
    *,
    corte: datetime | None = None,
) -> ResultadoCargaJsonl:
    """Process a UTF-8 JSONL file in order without calling beds or temporal evaluation."""
    if not ruta.is_file():
        raise FileNotFoundError(ruta)

    recibidos = 0
    aceptados = 0
    duplicados = 0
    rechazados: list[ItemRechazadoCarga] = []

    for raw_line in ruta.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            parsed = None

        if isinstance(parsed, dict) and corte is not None:
            fecha = _fecha_hora_linea(parsed)
            if fecha is not None and fecha > corte:
                continue

        recibidos += 1
        if isinstance(parsed, dict):
            resultado = procesar_evento_dict(parsed, repositorio, reloj)
        else:
            resultado = procesar_evento_crudo(line.encode("utf-8"), repositorio, reloj)

        if resultado.resultado is ResultadoRecepcion.ACEPTADO:
            aceptados += 1
        elif resultado.resultado is ResultadoRecepcion.DUPLICADO:
            duplicados += 1
        else:
            rechazados.append(
                ItemRechazadoCarga(
                    event_id=resultado.event_id,
                    motivo_codigo=(
                        resultado.motivo_codigo.value if resultado.motivo_codigo else None
                    ),
                )
            )

    return ResultadoCargaJsonl(
        recibidos=recibidos,
        aceptados=aceptados,
        duplicados=duplicados,
        rechazados=rechazados,
    )
