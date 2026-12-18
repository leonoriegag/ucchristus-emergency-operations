"""Application use case for event reception auditing and transactional processing."""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from urgencia.dominio.estados import aplicar_evento
from urgencia.dominio.modelos import (
    EstadoEpisodio,
    EventoDominio,
    EventoRecibidoRegistro,
    MotivoRechazo,
    ResultadoRecepcion,
    TipoEvento,
)
from urgencia.dominio.puertos import ConflictoIntegridadError, Reloj, Repositorio

_LOGGER = logging.getLogger("urgencia.aplicacion.procesar_evento")


@dataclass(frozen=True, slots=True)
class ResultadoProcesamientoEvento:
    """Result returned by the event ingestion and reception-audit use case."""

    resultado: ResultadoRecepcion
    event_id: str
    paciente_id: str | None = None
    episodio: int | None = None
    estado: EstadoEpisodio | None = None
    motivo_codigo: MotivoRechazo | None = None
    motivo: str | None = None
    es_error_formato: bool = False


def _sha256_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _hash_canonico(payload: dict[str, Any]) -> str:
    canonico = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _sha256_texto(canonico)


def _log_recepcion(
    event_id: str,
    paciente_id: str | None,
    resultado: ResultadoRecepcion,
    motivo_codigo: MotivoRechazo | None,
    inicio_ns: int,
) -> None:
    duracion_ms = round((time.perf_counter_ns() - inicio_ns) / 1_000_000, 2)
    _LOGGER.info(
        json.dumps(
            {
                "componente": "aplicacion",
                "operacion": "procesar_evento",
                "event_id": event_id,
                "paciente_id": paciente_id,
                "resultado": resultado.value,
                "motivo_codigo": motivo_codigo.value if motivo_codigo else None,
                "duracion_ms": duracion_ms,
            },
            ensure_ascii=False,
        )
    )


def _parsear_fecha_hora(raw: object) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def _parsear_tipo(raw: object) -> TipoEvento | None:
    if not isinstance(raw, str):
        return None
    try:
        return TipoEvento(raw.strip())
    except ValueError:
        return None


def _parsear_categoria(raw: object) -> int | None:
    if isinstance(raw, bool) or not isinstance(raw, int):
        return None
    return raw


def _resolver_conflicto_si_existe(
    *,
    event_id: str,
    paciente_id: str | None,
    tipo: TipoEvento | None,
    fecha_hora: datetime | None,
    categoria: int | None,
    box: str | None,
    raw_text: str,
    payload_hash: str,
    repo: Repositorio,
    reloj: Reloj,
    inicio_ns: int,
) -> ResultadoProcesamientoEvento | None:
    original = repo.obtener_evento_original(event_id)
    if original is None:
        return None
    return _resolver_repetido(
        original=original,
        event_id=event_id,
        paciente_id=paciente_id,
        tipo=tipo,
        fecha_hora=fecha_hora,
        categoria=categoria,
        box=box,
        raw_text=raw_text,
        payload_hash=payload_hash,
        repo=repo,
        reloj=reloj,
        inicio_ns=inicio_ns,
    )


def _registrar_rechazo_formato(
    *,
    repo: Repositorio,
    reloj: Reloj,
    event_id: str,
    paciente_id: str | None,
    raw_text: str,
    payload_hash: str,
    detalle: str,
    inicio_ns: int,
) -> ResultadoProcesamientoEvento:
    registro = EventoRecibidoRegistro(
        event_id=event_id,
        paciente_id=paciente_id,
        payload_json=raw_text,
        payload_hash=payload_hash,
        resultado=ResultadoRecepcion.RECHAZADO,
        motivo_codigo=MotivoRechazo.PAYLOAD_INVALIDO,
        recibido_en=reloj.ahora(),
    )
    try:
        repo.registrar_evento_recibido(registro)
    except ConflictoIntegridadError:
        res_race = _resolver_conflicto_si_existe(
            event_id=event_id,
            paciente_id=paciente_id,
            tipo=None,
            fecha_hora=None,
            categoria=None,
            box=None,
            raw_text=raw_text,
            payload_hash=payload_hash,
            repo=repo,
            reloj=reloj,
            inicio_ns=inicio_ns,
        )
        if res_race is not None:
            return res_race
        raise
    _log_recepcion(
        event_id,
        paciente_id,
        ResultadoRecepcion.RECHAZADO,
        MotivoRechazo.PAYLOAD_INVALIDO,
        inicio_ns,
    )
    return ResultadoProcesamientoEvento(
        resultado=ResultadoRecepcion.RECHAZADO,
        event_id=event_id,
        paciente_id=paciente_id,
        motivo_codigo=MotivoRechazo.PAYLOAD_INVALIDO,
        motivo=detalle,
        es_error_formato=True,
    )


def _resolver_repetido(
    *,
    original: EventoRecibidoRegistro,
    event_id: str,
    paciente_id: str | None,
    tipo: TipoEvento | None,
    fecha_hora: datetime | None,
    categoria: int | None,
    box: str | None,
    raw_text: str,
    payload_hash: str,
    repo: Repositorio,
    reloj: Reloj,
    inicio_ns: int,
) -> ResultadoProcesamientoEvento:
    if original.payload_hash == payload_hash:
        registro = EventoRecibidoRegistro(
            event_id=event_id,
            paciente_id=paciente_id,
            tipo=tipo,
            fecha_hora=fecha_hora,
            categoria=categoria,
            box=box,
            payload_json=raw_text,
            payload_hash=payload_hash,
            resultado=ResultadoRecepcion.DUPLICADO,
            motivo_codigo=None,
            recibido_en=reloj.ahora(),
        )
        repo.registrar_evento_recibido(registro)
        _log_recepcion(event_id, paciente_id, ResultadoRecepcion.DUPLICADO, None, inicio_ns)
        return ResultadoProcesamientoEvento(
            resultado=ResultadoRecepcion.DUPLICADO,
            event_id=event_id,
            paciente_id=paciente_id,
        )

    registro = EventoRecibidoRegistro(
        event_id=event_id,
        paciente_id=paciente_id,
        tipo=tipo,
        fecha_hora=fecha_hora,
        categoria=categoria,
        box=box,
        payload_json=raw_text,
        payload_hash=payload_hash,
        resultado=ResultadoRecepcion.RECHAZADO,
        motivo_codigo=MotivoRechazo.DUPLICADO_INCONSISTENTE,
        recibido_en=reloj.ahora(),
    )
    repo.registrar_evento_recibido(registro)
    _log_recepcion(
        event_id,
        paciente_id,
        ResultadoRecepcion.RECHAZADO,
        MotivoRechazo.DUPLICADO_INCONSISTENTE,
        inicio_ns,
    )
    return ResultadoProcesamientoEvento(
        resultado=ResultadoRecepcion.RECHAZADO,
        event_id=event_id,
        paciente_id=paciente_id,
        motivo_codigo=MotivoRechazo.DUPLICADO_INCONSISTENTE,
        motivo=f"Conflicting payload for duplicate event_id {event_id}",
    )


def procesar_evento_crudo(
    raw_body: bytes,
    repo: Repositorio,
    reloj: Reloj,
) -> ResultadoProcesamientoEvento:
    """Parse, audit, deduplicate, and process a raw JSON event payload."""
    inicio_ns = time.perf_counter_ns()
    raw_text = raw_body.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return _registrar_rechazo_formato(
            repo=repo,
            reloj=reloj,
            event_id=f"INVALID:{uuid.uuid4()}",
            paciente_id=None,
            raw_text=raw_text,
            payload_hash=_sha256_texto(raw_text),
            detalle="Malformed JSON payload",
            inicio_ns=inicio_ns,
        )

    if not isinstance(parsed, dict):
        return _registrar_rechazo_formato(
            repo=repo,
            reloj=reloj,
            event_id=f"INVALID:{uuid.uuid4()}",
            paciente_id=None,
            raw_text=raw_text,
            payload_hash=_sha256_texto(raw_text),
            detalle="JSON payload must be an object",
            inicio_ns=inicio_ns,
        )

    return _procesar_objeto(parsed, raw_text, repo, reloj, inicio_ns)


def procesar_evento_dict(
    payload: dict[str, Any],
    repo: Repositorio,
    reloj: Reloj,
) -> ResultadoProcesamientoEvento:
    """Audit, deduplicate, and process an already-parsed event dictionary."""
    inicio_ns = time.perf_counter_ns()
    raw_text = json.dumps(payload, ensure_ascii=False)
    return _procesar_objeto(payload, raw_text, repo, reloj, inicio_ns)


def _procesar_objeto(
    payload: dict[str, Any],
    raw_text: str,
    repo: Repositorio,
    reloj: Reloj,
    inicio_ns: int,
) -> ResultadoProcesamientoEvento:
    raw_event_id = payload.get("event_id")
    raw_paciente_id = payload.get("paciente_id")
    event_id_valid = isinstance(raw_event_id, str) and bool(raw_event_id.strip())
    paciente_id_valid = isinstance(raw_paciente_id, str) and bool(raw_paciente_id.strip())

    event_id = raw_event_id.strip() if event_id_valid else f"INVALID:{uuid.uuid4()}"
    paciente_id = raw_paciente_id.strip() if paciente_id_valid else None
    payload_hash = _hash_canonico(payload)

    tipo = _parsear_tipo(payload.get("tipo"))
    fecha_hora = _parsear_fecha_hora(payload.get("fecha_hora"))
    categoria = _parsear_categoria(payload.get("categoria"))
    box_raw = payload.get("box")
    box = box_raw.strip() if isinstance(box_raw, str) and box_raw.strip() else None

    if event_id_valid:
        original = repo.obtener_evento_original(event_id)
        if original is not None:
            return _resolver_repetido(
                original=original,
                event_id=event_id,
                paciente_id=paciente_id,
                tipo=tipo,
                fecha_hora=fecha_hora,
                categoria=categoria,
                box=box,
                raw_text=raw_text,
                payload_hash=payload_hash,
                repo=repo,
                reloj=reloj,
                inicio_ns=inicio_ns,
            )

    if not event_id_valid or not paciente_id_valid:
        return _registrar_rechazo_formato(
            repo=repo,
            reloj=reloj,
            event_id=event_id,
            paciente_id=paciente_id,
            raw_text=raw_text,
            payload_hash=payload_hash,
            detalle="Missing required identifier(s): event_id and paciente_id",
            inicio_ns=inicio_ns,
        )

    if tipo is None or fecha_hora is None:
        motivo = "Invalid or missing 'tipo' or 'fecha_hora' (expected YYYY-MM-DDTHH:MM)"
        registro = EventoRecibidoRegistro(
            event_id=event_id,
            paciente_id=paciente_id,
            tipo=tipo,
            fecha_hora=fecha_hora,
            categoria=categoria,
            box=box,
            payload_json=raw_text,
            payload_hash=payload_hash,
            resultado=ResultadoRecepcion.RECHAZADO,
            motivo_codigo=MotivoRechazo.PAYLOAD_INVALIDO,
            recibido_en=reloj.ahora(),
        )
        try:
            repo.registrar_evento_recibido(registro)
        except ConflictoIntegridadError:
            res_race = _resolver_conflicto_si_existe(
                event_id=event_id,
                paciente_id=paciente_id,
                tipo=tipo,
                fecha_hora=fecha_hora,
                categoria=categoria,
                box=box,
                raw_text=raw_text,
                payload_hash=payload_hash,
                repo=repo,
                reloj=reloj,
                inicio_ns=inicio_ns,
            )
            if res_race is not None:
                return res_race
            raise
        _log_recepcion(
            event_id,
            paciente_id,
            ResultadoRecepcion.RECHAZADO,
            MotivoRechazo.PAYLOAD_INVALIDO,
            inicio_ns,
        )
        return ResultadoProcesamientoEvento(
            resultado=ResultadoRecepcion.RECHAZADO,
            event_id=event_id,
            paciente_id=paciente_id,
            motivo_codigo=MotivoRechazo.PAYLOAD_INVALIDO,
            motivo=motivo,
        )

    evento = EventoDominio(
        event_id=event_id,
        paciente_id=paciente_id,
        tipo=tipo,
        fecha_hora=fecha_hora,
        categoria=categoria,
        box=box,
    )

    try:
        resultado_tx = _ejecutar_transaccion_evento(
            evento=evento,
            raw_text=raw_text,
            payload_hash=payload_hash,
            repo=repo,
            reloj=reloj,
        )
    except ConflictoIntegridadError:
        res_race = _resolver_conflicto_si_existe(
            event_id=event_id,
            paciente_id=paciente_id,
            tipo=tipo,
            fecha_hora=fecha_hora,
            categoria=categoria,
            box=box,
            raw_text=raw_text,
            payload_hash=payload_hash,
            repo=repo,
            reloj=reloj,
            inicio_ns=inicio_ns,
        )
        if res_race is not None:
            return res_race
        raise
    except Exception:
        _registrar_fallo_procesamiento(
            evento=evento,
            raw_text=raw_text,
            payload_hash=payload_hash,
            repo=repo,
            reloj=reloj,
            inicio_ns=inicio_ns,
        )
        raise

    _log_recepcion(
        event_id,
        paciente_id,
        resultado_tx.resultado,
        resultado_tx.motivo_codigo,
        inicio_ns,
    )
    return resultado_tx


def _ejecutar_transaccion_evento(
    *,
    evento: EventoDominio,
    raw_text: str,
    payload_hash: str,
    repo: Repositorio,
    reloj: Reloj,
) -> ResultadoProcesamientoEvento:
    def _tx(tx_repo: Repositorio) -> ResultadoProcesamientoEvento:
        episodio_actual = tx_repo.obtener_episodio(evento.paciente_id)
        transicion = aplicar_evento(episodio_actual, evento)

        if not transicion.aceptado or transicion.episodio_nuevo is None:
            tx_repo.registrar_evento_recibido(
                EventoRecibidoRegistro(
                    event_id=evento.event_id,
                    paciente_id=evento.paciente_id,
                    tipo=evento.tipo,
                    fecha_hora=evento.fecha_hora,
                    categoria=evento.categoria,
                    box=evento.box,
                    payload_json=raw_text,
                    payload_hash=payload_hash,
                    resultado=ResultadoRecepcion.RECHAZADO,
                    motivo_codigo=transicion.motivo_codigo,
                    recibido_en=reloj.ahora(),
                )
            )
            return ResultadoProcesamientoEvento(
                resultado=ResultadoRecepcion.RECHAZADO,
                event_id=evento.event_id,
                paciente_id=evento.paciente_id,
                motivo_codigo=transicion.motivo_codigo,
                motivo=transicion.detalle,
            )

        episodio_nuevo = transicion.episodio_nuevo
        tx_repo.guardar_episodio(episodio_nuevo, transicion.cambio_estado)
        tx_repo.actualizar_reloj_dominio(evento.fecha_hora)
        tx_repo.registrar_evento_recibido(
            EventoRecibidoRegistro(
                event_id=evento.event_id,
                paciente_id=evento.paciente_id,
                episodio=episodio_nuevo.episodio,
                tipo=evento.tipo,
                fecha_hora=evento.fecha_hora,
                categoria=evento.categoria,
                box=evento.box,
                payload_json=raw_text,
                payload_hash=payload_hash,
                resultado=ResultadoRecepcion.ACEPTADO,
                motivo_codigo=None,
                recibido_en=reloj.ahora(),
            )
        )
        return ResultadoProcesamientoEvento(
            resultado=ResultadoRecepcion.ACEPTADO,
            event_id=evento.event_id,
            paciente_id=evento.paciente_id,
            episodio=episodio_nuevo.episodio,
            estado=episodio_nuevo.estado,
        )

    return repo.ejecutar_en_transaccion(_tx)


def _registrar_fallo_procesamiento(
    *,
    evento: EventoDominio,
    raw_text: str,
    payload_hash: str,
    repo: Repositorio,
    reloj: Reloj,
    inicio_ns: int,
) -> None:
    try:
        repo.registrar_evento_recibido(
            EventoRecibidoRegistro(
                event_id=evento.event_id,
                paciente_id=evento.paciente_id,
                tipo=evento.tipo,
                fecha_hora=evento.fecha_hora,
                categoria=evento.categoria,
                box=evento.box,
                payload_json=raw_text,
                payload_hash=payload_hash,
                resultado=ResultadoRecepcion.RECHAZADO,
                motivo_codigo=MotivoRechazo.ERROR_PROCESAMIENTO,
                recibido_en=reloj.ahora(),
            )
        )
        _log_recepcion(
            evento.event_id,
            evento.paciente_id,
            ResultadoRecepcion.RECHAZADO,
            MotivoRechazo.ERROR_PROCESAMIENTO,
            inicio_ns,
        )
    except Exception:
        _LOGGER.exception("Failed to persist compensating audit record for %s", evento.event_id)
