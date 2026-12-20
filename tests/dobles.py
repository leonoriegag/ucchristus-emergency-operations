"""Deterministic in-memory test doubles for Reloj, Repositorio, and ConectorCamas."""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta
from typing import TypeVar

from urgencia.dominio.modelos import (
    AlertaDominio,
    AlertaPersistida,
    CambioEstadoDominio,
    EpisodioPaciente,
    EstadoEpisodio,
    EventoRecibidoRegistro,
    MotivoRechazo,
    ResultadoEvaluacionTemporal,
    ResultadoRecepcion,
)
from urgencia.dominio.puertos import (
    AsignacionBoxRegistro,
    AsignacionExterna,
    ConflictoIntegridadError,
    EstadoIntentoCamas,
    IntentoAsignacionRegistro,
    Repositorio,
    ResultadoAsignacionCamas,
)

T = TypeVar("T")


class RelojFijo:
    """Deterministic controllable clock double."""

    def __init__(self, inicial: datetime) -> None:
        self._validar_naive(inicial)
        self._ahora = inicial

    def ahora(self) -> datetime:
        """Return the current fixed naive datetime."""
        return self._ahora

    def fijar(self, momento: datetime) -> datetime:
        """Set the fixed clock to a specific naive datetime."""
        self._validar_naive(momento)
        self._ahora = momento
        return self._ahora

    def avanzar(self, delta: timedelta) -> datetime:
        """Advance the fixed clock by the given timedelta."""
        self._ahora = self._ahora + delta
        return self._ahora

    @staticmethod
    def _validar_naive(momento: datetime) -> None:
        if momento.tzinfo is not None:
            raise ValueError("RelojFijo requires a naive local datetime")


class RepositorioEnMemoria:
    """In-memory Repositorio double with snapshot rollback on transaction failure."""

    def __init__(self) -> None:
        self._reloj_dominio: datetime | None = None
        self._episodios: dict[str, EpisodioPaciente] = {}
        self._cambios: list[CambioEstadoDominio] = []
        self._alertas: dict[str, AlertaDominio] = {}
        self._eventos_recibidos: list[EventoRecibidoRegistro] = []
        self._asignaciones: dict[str, AsignacionBoxRegistro] = {}
        self._intentos: list[IntentoAsignacionRegistro] = []
        self._en_transaccion = False

    @property
    def en_transaccion(self) -> bool:
        """Whether a write unit of work is currently open (test spy)."""
        return self._en_transaccion

    def ejecutar_en_transaccion(self, fn: Callable[[Repositorio], T]) -> T:
        """Execute callback atomically, rolling back state on exception."""
        snap_reloj = deepcopy(self._reloj_dominio)
        snap_episodios = deepcopy(self._episodios)
        snap_cambios = deepcopy(self._cambios)
        snap_alertas = deepcopy(self._alertas)
        snap_eventos = deepcopy(self._eventos_recibidos)
        snap_asignaciones = deepcopy(self._asignaciones)
        snap_intentos = deepcopy(self._intentos)
        self._en_transaccion = True
        try:
            return fn(self)
        except BaseException:
            self._reloj_dominio = snap_reloj
            self._episodios = snap_episodios
            self._cambios = snap_cambios
            self._alertas = snap_alertas
            self._eventos_recibidos = snap_eventos
            self._asignaciones = snap_asignaciones
            self._intentos = snap_intentos
            raise
        finally:
            self._en_transaccion = False

    def obtener_reloj_dominio(self) -> datetime | None:
        """Return the stored domain clock timestamp."""
        return self._reloj_dominio

    def actualizar_reloj_dominio(self, momento: datetime) -> None:
        """Update the stored domain clock timestamp monotonically (minute precision)."""
        normalizado = momento.replace(second=0, microsecond=0)
        if self._reloj_dominio is None or normalizado > self._reloj_dominio:
            self._reloj_dominio = normalizado

    def guardar_episodio(
        self,
        episodio: EpisodioPaciente,
        cambio: CambioEstadoDominio | None = None,
    ) -> None:
        """Store or replace an episode snapshot and append optional audit record."""
        self._episodios[episodio.paciente_id] = episodio
        if cambio is not None:
            self._cambios.append(cambio)

    def registrar_cambio_estado(self, cambio: CambioEstadoDominio) -> None:
        """Append an immutable state-change audit record."""
        self._cambios.append(cambio)

    def obtener_episodio(self, paciente_id: str) -> EpisodioPaciente | None:
        """Return the current or most recent episode snapshot for a patient."""
        return self._episodios.get(paciente_id)

    def obtener_evento_original(self, event_id: str) -> EventoRecibidoRegistro | None:
        """Return the original non-duplicate reception record for an event_id."""
        for reg in self._eventos_recibidos:
            if reg.event_id == event_id and (
                reg.resultado is ResultadoRecepcion.ACEPTADO
                or (
                    reg.resultado is ResultadoRecepcion.RECHAZADO
                    and reg.motivo_codigo is not MotivoRechazo.DUPLICADO_INCONSISTENTE
                )
            ):
                return reg
        return None

    def registrar_evento_recibido(self, registro: EventoRecibidoRegistro) -> None:
        """Append an immutable reception audit record."""
        self._eventos_recibidos.append(registro)

    def listar_episodios_en_cola(self) -> list[EpisodioPaciente]:
        """Return all episodes currently in EN_COLA state."""
        return [
            ep for ep in self._episodios.values() if ep.estado is EstadoEpisodio.EN_COLA
        ]

    def listar_claves_alerta_excedido(self) -> set[tuple[str, int]]:
        """Return (paciente_id, episodio) keys that already have a tiempo_excedido alert."""
        return {
            (alerta.paciente_id, alerta.episodio)
            for alerta in self._alertas.values()
            if alerta.tipo == "tiempo_excedido"
            and alerta.paciente_id is not None
            and alerta.episodio is not None
        }

    def obtener_ultima_saturacion_en(self) -> datetime | None:
        """Return the emitida_en timestamp of the most recent saturacion alert."""
        fechas = [
            alerta.emitida_en
            for alerta in self._alertas.values()
            if alerta.tipo == "saturacion"
        ]
        return max(fechas) if fechas else None

    def registrar_evaluacion_temporal(self, resultado: ResultadoEvaluacionTemporal) -> None:
        """Persist escalations and alerts idempotently."""
        for ep_escalado in resultado.episodios_escalados:
            actual = self._episodios.get(ep_escalado.paciente_id)
            if (
                actual is not None
                and actual.episodio == ep_escalado.episodio
                and actual.escalada_a is None
            ):
                self._episodios[ep_escalado.paciente_id] = replace(
                    actual, escalada_a=ep_escalado.escalada_a
                )
        for cambio in resultado.cambios_escalamiento:
            self._cambios.append(cambio)
        for alerta in resultado.alertas_tiempo_excedido:
            normalizada = replace(
                alerta, emitida_en=alerta.emitida_en.replace(second=0, microsecond=0)
            )
            self._alertas.setdefault(normalizada.clave_dedup, normalizada)
        if resultado.alerta_saturacion is not None:
            sat_normalizada = replace(
                resultado.alerta_saturacion,
                emitida_en=resultado.alerta_saturacion.emitida_en.replace(second=0, microsecond=0),
            )
            self._alertas.setdefault(sat_normalizada.clave_dedup, sat_normalizada)

    def listar_alertas(
        self,
        *,
        tipo: str | None = None,
        paciente_id: str | None = None,
        desde: datetime | None = None,
        hasta: datetime | None = None,
        limit: int = 100,
    ) -> tuple[int, list[AlertaPersistida]]:
        """Return (total_matching, alerts) filtered and ordered newest-first."""
        items = [
            AlertaPersistida(
                id=idx,
                tipo=alerta.tipo,
                emitida_en=alerta.emitida_en,
                desde_en=alerta.desde_en,
                paciente_id=alerta.paciente_id,
                episodio=alerta.episodio,
                datos=dict(alerta.datos),
            )
            for idx, alerta in enumerate(self._alertas.values(), start=1)
        ]
        filtradas = [
            a
            for a in items
            if (tipo is None or a.tipo == tipo)
            and (paciente_id is None or a.paciente_id == paciente_id)
            and (desde is None or a.emitida_en >= desde)
            and (hasta is None or a.emitida_en <= hasta)
        ]
        filtradas.sort(key=lambda a: (a.emitida_en, a.id), reverse=True)
        return len(filtradas), filtradas[:limit]

    def asegurar_asignacion_box(
        self,
        clave: str,
        paciente_id: str,
        episodio: int,
        en_curso_desde: datetime,
    ) -> AsignacionBoxRegistro:
        """Insert a parent assignment row if missing."""
        existente = self._asignaciones.get(clave)
        if existente is not None:
            if existente.paciente_id != paciente_id or existente.episodio != episodio:
                raise ConflictoIntegridadError(
                    f"asignacion_box {clave} belongs to "
                    f"{existente.paciente_id}/{existente.episodio}",
                    codigo="conflicto_clave",
                )
            return existente
        for fila in self._asignaciones.values():
            if fila.paciente_id == paciente_id and fila.episodio == episodio:
                raise ConflictoIntegridadError(
                    f"UNIQUE constraint failed: asignacion_box.paciente_id, "
                    f"asignacion_box.episodio ({paciente_id}, {episodio})",
                    codigo="conflicto_episodio",
                )
        fila = AsignacionBoxRegistro(
            clave=clave,
            paciente_id=paciente_id,
            episodio=episodio,
            estado="EN_CURSO",
            box=None,
            total_intentos=0,
            ultimo_error=None,
            en_curso_desde=en_curso_desde,
        )
        self._asignaciones[clave] = fila
        return fila

    def registrar_intento_asignacion(self, intento: IntentoAsignacionRegistro) -> None:
        """Append an attempt and update parent counters without writing box."""
        self._intentos.append(intento)
        padre = self._asignaciones.get(intento.clave)
        if padre is None:
            raise KeyError(f"Missing asignacion_box for clave {intento.clave}")
        ultimo_error = (
            None if intento.resultado is EstadoIntentoCamas.OK else intento.resultado.value
        )
        self._asignaciones[intento.clave] = AsignacionBoxRegistro(
            clave=padre.clave,
            paciente_id=padre.paciente_id,
            episodio=padre.episodio,
            estado=padre.estado,
            box=padre.box,
            total_intentos=padre.total_intentos + 1,
            ultimo_error=ultimo_error if ultimo_error is not None else padre.ultimo_error,
            en_curso_desde=padre.en_curso_desde,
        )

    def listar_intentos_asignacion(self, clave: str) -> list[IntentoAsignacionRegistro]:
        """Return attempts for clave ordered by numero_intento."""
        return sorted(
            [i for i in self._intentos if i.clave == clave],
            key=lambda i: i.numero_intento,
        )

    def obtener_asignacion_box(self, clave: str) -> AsignacionBoxRegistro | None:
        """Return the parent assignment row if present."""
        return self._asignaciones.get(clave)

    def buscar_box_activo(self, box: str) -> AsignacionBoxRegistro | None:
        """Return the active assignment that holds box, if any."""
        for fila in self._asignaciones.values():
            if fila.estado == "BOX_ASIGNADO" and fila.box == box:
                return fila
        return None

    def reclamar_asignacion_box(
        self,
        clave: str,
        paciente_id: str,
        episodio: int,
        en_curso_desde: datetime,
    ) -> AsignacionBoxRegistro:
        """Claim EN_CURSO, keeping box, total_intentos, and ultimo_error."""
        existente = self._asignaciones.get(clave)
        if existente is not None and (
            existente.paciente_id != paciente_id or existente.episodio != episodio
        ):
            raise ConflictoIntegridadError(
                f"asignacion_box {clave} belongs to {existente.paciente_id}/{existente.episodio}",
                codigo="conflicto_clave",
            )
        for fila in self._asignaciones.values():
            if (
                fila.clave != clave
                and fila.paciente_id == paciente_id
                and fila.episodio == episodio
            ):
                raise ConflictoIntegridadError(
                    f"UNIQUE constraint failed: asignacion_box.paciente_id, "
                    f"asignacion_box.episodio ({paciente_id}, {episodio})",
                    codigo="conflicto_episodio",
                )
        if existente is None:
            fila = AsignacionBoxRegistro(
                clave=clave,
                paciente_id=paciente_id,
                episodio=episodio,
                estado="EN_CURSO",
                box=None,
                total_intentos=0,
                ultimo_error=None,
                en_curso_desde=en_curso_desde,
            )
        else:
            fila = AsignacionBoxRegistro(
                clave=existente.clave,
                paciente_id=existente.paciente_id,
                episodio=existente.episodio,
                estado="EN_CURSO",
                box=existente.box,
                total_intentos=existente.total_intentos,
                ultimo_error=existente.ultimo_error,
                en_curso_desde=en_curso_desde,
            )
        self._asignaciones[clave] = fila
        return fila

    def actualizar_cierre_asignacion(
        self,
        clave: str,
        estado: str,
        box: str | None,
        ultimo_error: str | None,
    ) -> AsignacionBoxRegistro:
        """Update close fields and leave attempt counters unchanged."""
        padre = self._asignaciones.get(clave)
        if padre is None:
            raise ConflictoIntegridadError(
                f"asignacion_box missing: {clave}",
                codigo="conflicto_integridad",
            )
        if estado == "BOX_ASIGNADO" and box is not None:
            for otra in self._asignaciones.values():
                if otra.clave != clave and otra.estado == "BOX_ASIGNADO" and otra.box == box:
                    raise ConflictoIntegridadError(
                        f"UNIQUE constraint failed: asignacion_box.box ({box})",
                        codigo="conflicto_integridad",
                    )
        fila = AsignacionBoxRegistro(
            clave=padre.clave,
            paciente_id=padre.paciente_id,
            episodio=padre.episodio,
            estado=estado,
            box=box,
            total_intentos=padre.total_intentos,
            ultimo_error=ultimo_error,
            en_curso_desde=padre.en_curso_desde,
        )
        self._asignaciones[clave] = fila
        return fila

    def registrar_alerta(self, alerta: AlertaDominio) -> None:
        """Insert the alert when its dedup key is new."""
        self._alertas.setdefault(alerta.clave_dedup, alerta)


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
