"""SQLite repository adapter implementing the Repositorio port."""

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from urgencia.dominio.modelos import (
    AlertaDominio,
    AlertaPersistida,
    CambioEstadoDominio,
    EpisodioPaciente,
    EstadoBox,
    EstadoEpisodio,
    EventoRecibidoRegistro,
    MotivoRechazo,
    ResultadoEvaluacionTemporal,
    ResultadoRecepcion,
    TipoEvento,
)
from urgencia.dominio.puertos import (
    AsignacionBoxRegistro,
    ConflictoIntegridadError,
    EstadoIntentoCamas,
    IntentoAsignacionRegistro,
    Repositorio,
)
from urgencia.infraestructura.persistencia.bd import abrir_conexion, transaccion_escritura

T = TypeVar("T")


def _clasificar_conflicto_asignacion(exc: ConflictoIntegridadError) -> ConflictoIntegridadError:
    """Classify assignment-parent integrity failures only (not other SQLite writes)."""
    if exc.codigo in {"paciente_desconocido", "conflicto_episodio", "conflicto_clave"}:
        return exc
    mensaje = str(exc)
    lower = mensaje.lower()
    if "foreign key" in lower:
        return ConflictoIntegridadError(mensaje, codigo="paciente_desconocido")
    if "unique constraint" in lower and "asignacion_box" in lower and "paciente_id" in lower:
        return ConflictoIntegridadError(mensaje, codigo="conflicto_episodio")
    return ConflictoIntegridadError(mensaje, codigo="conflicto_integridad")


class RepositorioSQLite:
    """SQLite-backed Repositorio using WAL mode and BEGIN IMMEDIATE transactions."""

    def __init__(self, db_path: Path, _conn: sqlite3.Connection | None = None) -> None:
        self._db_path = db_path
        self._conn = _conn

    @property
    def en_transaccion(self) -> bool:
        """Whether this instance is bound to an open write connection."""
        return self._conn is not None

    def ejecutar_en_transaccion(self, fn: Callable[[Repositorio], T]) -> T:
        """Execute callback inside a BEGIN IMMEDIATE transaction."""
        if self._conn is not None:
            return fn(self)
        try:
            with abrir_conexion(self._db_path) as conn, transaccion_escritura(conn):
                tx_repo = type(self)(self._db_path, _conn=conn)
                return fn(tx_repo)
        except sqlite3.IntegrityError as exc:
            raise ConflictoIntegridadError(str(exc)) from exc

    def obtener_reloj_dominio(self) -> datetime | None:
        """Read sistema.reloj_de_dominio from SQLite."""
        return self._ejecutar_lectura(self._read_reloj)

    def actualizar_reloj_dominio(self, momento: datetime) -> None:
        """Persist sistema.reloj_de_dominio monotonically in YYYY-MM-DDTHH:MM format."""
        valor = momento.strftime("%Y-%m-%dT%H:%M")
        self._ejecutar_escritura(
            lambda conn: conn.execute(
                """
                UPDATE sistema
                SET reloj_de_dominio = ?
                WHERE id = 1 AND (reloj_de_dominio IS NULL OR reloj_de_dominio < ?);
                """,
                (valor, valor),
            )
        )

    def listar_episodios_en_cola(self) -> list[EpisodioPaciente]:
        """Return all episodes currently in EN_COLA state."""
        return self._ejecutar_lectura(self._read_episodios_en_cola)

    def listar_claves_alerta_excedido(self) -> set[tuple[str, int]]:
        """Return (paciente_id, episodio) keys that already have a tiempo_excedido alert."""
        return self._ejecutar_lectura(self._read_claves_excedido)

    def obtener_ultima_saturacion_en(self) -> datetime | None:
        """Return the emitida_en timestamp of the most recent saturacion alert."""
        return self._ejecutar_lectura(self._read_ultima_saturacion)

    def registrar_evaluacion_temporal(self, resultado: ResultadoEvaluacionTemporal) -> None:
        """Persist escalations and alerts atomically and idempotently."""
        self._ejecutar_escritura(lambda conn: self._write_evaluacion_temporal(conn, resultado))

    def guardar_episodio(
        self,
        episodio: EpisodioPaciente,
        cambio: CambioEstadoDominio | None = None,
    ) -> None:
        """Upsert patient episode snapshot and append optional state-change audit row."""
        self._ejecutar_escritura(lambda conn: self._write_episodio(conn, episodio, cambio))

    def registrar_cambio_estado(self, cambio: CambioEstadoDominio) -> None:
        """Append an immutable state-change audit row to cambio_estado."""
        self._ejecutar_escritura(lambda conn: self._insert_cambio_estado(conn, cambio))

    def obtener_episodio(self, paciente_id: str) -> EpisodioPaciente | None:
        """Return the current or most recent episode snapshot for a patient, if any."""
        return self._ejecutar_lectura(lambda conn: self._read_episodio(conn, paciente_id))

    def obtener_evento_original(self, event_id: str) -> EventoRecibidoRegistro | None:
        """Return the original non-duplicate reception record for an event_id, if any."""
        return self._ejecutar_lectura(lambda conn: self._read_evento_original(conn, event_id))

    def registrar_evento_recibido(self, registro: EventoRecibidoRegistro) -> None:
        """Append an immutable reception audit row to evento_recibido."""
        self._ejecutar_escritura(lambda conn: self._insert_evento_recibido(conn, registro))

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
        return self._ejecutar_lectura(
            lambda conn: self._read_alertas(
                conn,
                tipo=tipo,
                paciente_id=paciente_id,
                desde=desde,
                hasta=hasta,
                limit=limit,
            )
        )

    def asegurar_asignacion_box(
        self,
        clave: str,
        paciente_id: str,
        episodio: int,
        en_curso_desde: datetime,
    ) -> AsignacionBoxRegistro:
        """Insert parent asignacion_box if missing; return the stored row."""

        def _write(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO asignacion_box (
                    clave, paciente_id, episodio, estado, box,
                    total_intentos, ultimo_error, en_curso_desde
                ) VALUES (?, ?, ?, 'EN_CURSO', NULL, 0, NULL, ?)
                ON CONFLICT(clave) DO NOTHING;
                """,
                (clave, paciente_id, episodio, en_curso_desde.strftime("%Y-%m-%dT%H:%M:%S")),
            )

        try:
            self._ejecutar_escritura(_write)
        except ConflictoIntegridadError as exc:
            raise _clasificar_conflicto_asignacion(exc) from exc
        fila = self.obtener_asignacion_box(clave)
        if fila is None:
            raise ConflictoIntegridadError(
                f"asignacion_box missing after insert: {clave}",
                codigo="conflicto_integridad",
            )
        if fila.paciente_id != paciente_id or fila.episodio != episodio:
            raise ConflictoIntegridadError(
                f"asignacion_box {clave} belongs to {fila.paciente_id}/{fila.episodio}",
                codigo="conflicto_clave",
            )
        return fila

    def registrar_intento_asignacion(self, intento: IntentoAsignacionRegistro) -> None:
        """Append intento_asignacion and update parent counters without storing box."""
        ultimo_error = (
            None if intento.resultado is EstadoIntentoCamas.OK else intento.resultado.value
        )

        def _write(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO intento_asignacion (
                    clave, numero_intento, resultado, codigo_http,
                    latencia_ms, box, creado_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    intento.clave,
                    intento.numero_intento,
                    intento.resultado.value,
                    intento.codigo_http,
                    intento.latencia_ms,
                    intento.box,
                    intento.creado_en.strftime("%Y-%m-%dT%H:%M:%S"),
                ),
            )
            conn.execute(
                """
                UPDATE asignacion_box
                SET total_intentos = total_intentos + 1,
                    ultimo_error = CASE WHEN ? IS NULL THEN ultimo_error ELSE ? END
                WHERE clave = ?;
                """,
                (ultimo_error, ultimo_error, intento.clave),
            )

        self._ejecutar_escritura(_write)

    def listar_intentos_asignacion(self, clave: str) -> list[IntentoAsignacionRegistro]:
        """Return attempts for clave ordered by numero_intento."""
        return self._ejecutar_lectura(lambda conn: self._read_intentos(conn, clave))

    def obtener_asignacion_box(self, clave: str) -> AsignacionBoxRegistro | None:
        """Return the parent assignment row for clave."""
        return self._ejecutar_lectura(lambda conn: self._read_asignacion(conn, clave))

    def buscar_box_activo(self, box: str) -> AsignacionBoxRegistro | None:
        """Return the BOX_ASIGNADO row that holds box, using the open transaction."""
        return self._ejecutar_lectura(lambda conn: self._read_box_activo(conn, box))

    def reclamar_asignacion_box(
        self,
        clave: str,
        paciente_id: str,
        episodio: int,
        en_curso_desde: datetime,
    ) -> AsignacionBoxRegistro:
        """Claim EN_CURSO, preserving box, total_intentos, and ultimo_error."""

        def _write(conn: sqlite3.Connection) -> None:
            existente = self._read_asignacion(conn, clave)
            if existente is not None and (
                existente.paciente_id != paciente_id or existente.episodio != episodio
            ):
                raise ConflictoIntegridadError(
                    f"asignacion_box {clave} belongs to "
                    f"{existente.paciente_id}/{existente.episodio}",
                    codigo="conflicto_clave",
                )
            otro = conn.execute(
                """
                SELECT clave FROM asignacion_box
                WHERE paciente_id = ? AND episodio = ? AND clave != ?;
                """,
                (paciente_id, episodio, clave),
            ).fetchone()
            if otro is not None:
                raise ConflictoIntegridadError(
                    f"UNIQUE constraint failed: asignacion_box.paciente_id, "
                    f"asignacion_box.episodio ({paciente_id}, {episodio})",
                    codigo="conflicto_episodio",
                )
            momento = en_curso_desde.strftime("%Y-%m-%dT%H:%M:%S")
            if existente is None:
                conn.execute(
                    """
                    INSERT INTO asignacion_box (
                        clave, paciente_id, episodio, estado, box,
                        total_intentos, ultimo_error, en_curso_desde
                    ) VALUES (?, ?, ?, 'EN_CURSO', NULL, 0, NULL, ?);
                    """,
                    (clave, paciente_id, episodio, momento),
                )
            else:
                conn.execute(
                    """
                    UPDATE asignacion_box
                    SET estado = 'EN_CURSO', en_curso_desde = ?
                    WHERE clave = ?;
                    """,
                    (momento, clave),
                )

        try:
            self._ejecutar_escritura(_write)
        except ConflictoIntegridadError as exc:
            raise _clasificar_conflicto_asignacion(exc) from exc
        fila = self.obtener_asignacion_box(clave)
        if fila is None:
            raise ConflictoIntegridadError(
                f"asignacion_box missing after claim: {clave}",
                codigo="conflicto_integridad",
            )
        return fila

    def actualizar_cierre_asignacion(
        self,
        clave: str,
        estado: str,
        box: str | None,
        ultimo_error: str | None,
    ) -> AsignacionBoxRegistro:
        """Update close fields and leave attempt counters unchanged."""

        def _write(conn: sqlite3.Connection) -> None:
            cursor = conn.execute(
                """
                UPDATE asignacion_box
                SET estado = ?, box = ?, ultimo_error = ?
                WHERE clave = ?;
                """,
                (estado, box, ultimo_error, clave),
            )
            if cursor.rowcount == 0:
                raise ConflictoIntegridadError(
                    f"asignacion_box missing: {clave}",
                    codigo="conflicto_integridad",
                )

        self._ejecutar_escritura(_write)
        fila = self.obtener_asignacion_box(clave)
        if fila is None:
            raise ConflictoIntegridadError(
                f"asignacion_box missing after close: {clave}",
                codigo="conflicto_integridad",
            )
        return fila

    def registrar_alerta(self, alerta: AlertaDominio) -> None:
        """Insert an alert when clave_dedup is new."""
        self._ejecutar_escritura(lambda conn: self._insert_alerta(conn, alerta))

    def _ejecutar_lectura(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        if self._conn is not None:
            return fn(self._conn)
        with abrir_conexion(self._db_path) as conn:
            return fn(conn)

    def _ejecutar_escritura(self, fn: Callable[[sqlite3.Connection], object]) -> None:
        try:
            if self._conn is not None:
                fn(self._conn)
                return
            with abrir_conexion(self._db_path) as conn, transaccion_escritura(conn):
                fn(conn)
        except sqlite3.IntegrityError as exc:
            raise ConflictoIntegridadError(str(exc)) from exc

    @staticmethod
    def _read_reloj(conn: sqlite3.Connection) -> datetime | None:
        row = conn.execute("SELECT reloj_de_dominio FROM sistema WHERE id = 1;").fetchone()
        if row is None or row["reloj_de_dominio"] is None:
            return None
        return datetime.fromisoformat(str(row["reloj_de_dominio"]))

    @staticmethod
    def _read_episodios_en_cola(conn: sqlite3.Connection) -> list[EpisodioPaciente]:
        rows = conn.execute(
            "SELECT * FROM paciente WHERE estado = ?;",
            (EstadoEpisodio.EN_COLA.value,),
        ).fetchall()
        return [RepositorioSQLite._row_to_episodio(row) for row in rows]

    @staticmethod
    def _read_claves_excedido(conn: sqlite3.Connection) -> set[tuple[str, int]]:
        rows = conn.execute(
            """
            SELECT paciente_id, episodio
            FROM alerta
            WHERE tipo = 'tiempo_excedido'
              AND paciente_id IS NOT NULL
              AND episodio IS NOT NULL;
            """
        ).fetchall()
        return {(str(row["paciente_id"]), int(row["episodio"])) for row in rows}

    @staticmethod
    def _read_ultima_saturacion(conn: sqlite3.Connection) -> datetime | None:
        row = conn.execute(
            """
            SELECT emitida_en
            FROM alerta
            WHERE tipo = 'saturacion'
            ORDER BY emitida_en DESC, id DESC
            LIMIT 1;
            """
        ).fetchone()
        if row is None or row["emitida_en"] is None:
            return None
        return datetime.fromisoformat(str(row["emitida_en"]))

    @staticmethod
    def _write_evaluacion_temporal(
        conn: sqlite3.Connection,
        resultado: ResultadoEvaluacionTemporal,
    ) -> None:
        for ep in resultado.episodios_escalados:
            conn.execute(
                """
                UPDATE paciente
                SET escalada_a = ?
                WHERE paciente_id = ? AND episodio = ? AND escalada_a IS NULL;
                """,
                (ep.escalada_a, ep.paciente_id, ep.episodio),
            )
        for cambio in resultado.cambios_escalamiento:
            RepositorioSQLite._insert_cambio_estado(conn, cambio)
        for alerta in resultado.alertas_tiempo_excedido:
            RepositorioSQLite._insert_alerta(conn, alerta)
        if resultado.alerta_saturacion is not None:
            RepositorioSQLite._insert_alerta(conn, resultado.alerta_saturacion)

    @staticmethod
    def _write_episodio(
        conn: sqlite3.Connection,
        ep: EpisodioPaciente,
        cambio: CambioEstadoDominio | None,
    ) -> None:
        def _fmt(dt: datetime | None) -> str | None:
            return dt.strftime("%Y-%m-%dT%H:%M") if dt is not None else None

        conn.execute(
            """
            INSERT INTO paciente (
                paciente_id, episodio, estado, categoria, llegada_en, triage_en,
                triage_event_id, atencion_en, box_evento, cierre_en, tipo_cierre,
                escalada_a, ultimo_evento_en, estado_box, box
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(paciente_id) DO UPDATE SET
                episodio = excluded.episodio,
                estado = excluded.estado,
                categoria = excluded.categoria,
                llegada_en = excluded.llegada_en,
                triage_en = excluded.triage_en,
                triage_event_id = excluded.triage_event_id,
                atencion_en = excluded.atencion_en,
                box_evento = excluded.box_evento,
                cierre_en = excluded.cierre_en,
                tipo_cierre = excluded.tipo_cierre,
                escalada_a = excluded.escalada_a,
                ultimo_evento_en = excluded.ultimo_evento_en,
                estado_box = excluded.estado_box,
                box = excluded.box;
            """,
            (
                ep.paciente_id,
                ep.episodio,
                ep.estado.value,
                ep.categoria,
                ep.llegada_en.strftime("%Y-%m-%dT%H:%M"),
                _fmt(ep.triage_en),
                ep.triage_event_id,
                _fmt(ep.atencion_en),
                ep.box_evento,
                _fmt(ep.cierre_en),
                ep.tipo_cierre.value if ep.tipo_cierre is not None else None,
                ep.escalada_a,
                ep.ultimo_evento_en.strftime("%Y-%m-%dT%H:%M"),
                ep.estado_box.value,
                ep.box,
            ),
        )
        if cambio is not None:
            RepositorioSQLite._insert_cambio_estado(conn, cambio)

    @staticmethod
    def _insert_cambio_estado(
        conn: sqlite3.Connection,
        cambio: CambioEstadoDominio,
    ) -> None:
        detalle = (
            json.dumps({"motivo": cambio.detalle}, ensure_ascii=False)
            if cambio.detalle
            else None
        )
        conn.execute(
            """
            INSERT INTO cambio_estado (
                paciente_id, episodio, tipo, desde, hasta,
                ocurrido_en, registrado_en, causa_tipo, causa_id, detalle_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                cambio.paciente_id,
                cambio.episodio,
                cambio.tipo,
                cambio.desde,
                cambio.hasta,
                cambio.ocurrido_en.strftime("%Y-%m-%dT%H:%M"),
                cambio.registrado_en.strftime("%Y-%m-%dT%H:%M"),
                cambio.causa_tipo,
                cambio.causa_id,
                detalle,
            ),
        )

    @staticmethod
    def _insert_alerta(conn: sqlite3.Connection, alerta: AlertaDominio) -> None:
        datos_json = json.dumps(alerta.datos, ensure_ascii=False)
        conn.execute(
            """
            INSERT OR IGNORE INTO alerta (
                tipo, emitida_en, desde_en, paciente_id, episodio, clave_dedup, datos_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                alerta.tipo,
                alerta.emitida_en.strftime("%Y-%m-%dT%H:%M"),
                alerta.desde_en.strftime("%Y-%m-%dT%H:%M"),
                alerta.paciente_id,
                alerta.episodio,
                alerta.clave_dedup,
                datos_json,
            ),
        )

    @staticmethod
    def _read_alertas(
        conn: sqlite3.Connection,
        *,
        tipo: str | None,
        paciente_id: str | None,
        desde: datetime | None,
        hasta: datetime | None,
        limit: int,
    ) -> tuple[int, list[AlertaPersistida]]:
        clauses: list[str] = []
        params: list[object] = []
        if tipo is not None:
            clauses.append("tipo = ?")
            params.append(tipo)
        if paciente_id is not None:
            clauses.append("paciente_id = ?")
            params.append(paciente_id)
        if desde is not None:
            clauses.append("emitida_en >= ?")
            params.append(desde.strftime("%Y-%m-%dT%H:%M"))
        if hasta is not None:
            clauses.append("emitida_en <= ?")
            params.append(hasta.strftime("%Y-%m-%dT%H:%M"))

        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        count_row = conn.execute(f"SELECT COUNT(*) FROM alerta{where_sql};", params).fetchone()
        total = int(count_row[0]) if count_row is not None else 0

        rows = conn.execute(
            f"""
            SELECT id, tipo, emitida_en, desde_en, paciente_id, episodio, datos_json
            FROM alerta{where_sql}
            ORDER BY emitida_en DESC, id DESC
            LIMIT ?;
            """,
            [*params, limit],
        ).fetchall()
        alertas = [
            AlertaPersistida(
                id=int(row["id"]),
                tipo=str(row["tipo"]),
                emitida_en=datetime.fromisoformat(str(row["emitida_en"])),
                desde_en=datetime.fromisoformat(str(row["desde_en"])),
                paciente_id=str(row["paciente_id"]) if row["paciente_id"] is not None else None,
                episodio=int(row["episodio"]) if row["episodio"] is not None else None,
                datos=json.loads(str(row["datos_json"])) if row["datos_json"] else {},
            )
            for row in rows
        ]
        return total, alertas

    @staticmethod
    def _read_episodio(conn: sqlite3.Connection, paciente_id: str) -> EpisodioPaciente | None:
        row = conn.execute(
            "SELECT * FROM paciente WHERE paciente_id = ?;",
            (paciente_id,),
        ).fetchone()
        return RepositorioSQLite._row_to_episodio(row) if row is not None else None

    @staticmethod
    def _read_evento_original(
        conn: sqlite3.Connection, event_id: str
    ) -> EventoRecibidoRegistro | None:
        row = conn.execute(
            """
            SELECT *
            FROM evento_recibido
            WHERE event_id = ?
              AND (
                  resultado = 'aceptado'
                  OR (
                      resultado = 'rechazado'
                      AND COALESCE(motivo_codigo, '') != 'duplicado_inconsistente'
                  )
              )
            ORDER BY id ASC
            LIMIT 1;
            """,
            (event_id,),
        ).fetchone()
        return RepositorioSQLite._row_to_evento_recibido(row) if row is not None else None

    @staticmethod
    def _insert_evento_recibido(
        conn: sqlite3.Connection, registro: EventoRecibidoRegistro
    ) -> None:
        fecha_hora_str = (
            registro.fecha_hora.strftime("%Y-%m-%dT%H:%M")
            if registro.fecha_hora is not None
            else None
        )
        conn.execute(
            """
            INSERT INTO evento_recibido (
                event_id, paciente_id, episodio, tipo, fecha_hora, categoria, box,
                payload_json, payload_hash, resultado, motivo_codigo, recibido_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                registro.event_id,
                registro.paciente_id,
                registro.episodio,
                registro.tipo.value if registro.tipo is not None else None,
                fecha_hora_str,
                registro.categoria,
                registro.box,
                registro.payload_json,
                registro.payload_hash,
                registro.resultado.value,
                registro.motivo_codigo.value if registro.motivo_codigo is not None else None,
                registro.recibido_en.strftime("%Y-%m-%dT%H:%M:%S"),
            ),
        )

    @staticmethod
    def _row_to_evento_recibido(row: sqlite3.Row) -> EventoRecibidoRegistro:
        fecha_raw = row["fecha_hora"]
        tipo_raw = row["tipo"]
        motivo_raw = row["motivo_codigo"]
        return EventoRecibidoRegistro(
            event_id=str(row["event_id"]),
            paciente_id=str(row["paciente_id"]) if row["paciente_id"] is not None else None,
            episodio=int(row["episodio"]) if row["episodio"] is not None else None,
            tipo=TipoEvento(str(tipo_raw)) if tipo_raw is not None else None,
            fecha_hora=datetime.fromisoformat(str(fecha_raw)) if fecha_raw is not None else None,
            categoria=int(row["categoria"]) if row["categoria"] is not None else None,
            box=str(row["box"]) if row["box"] is not None else None,
            payload_json=str(row["payload_json"]),
            payload_hash=str(row["payload_hash"]),
            resultado=ResultadoRecepcion(str(row["resultado"])),
            motivo_codigo=MotivoRechazo(str(motivo_raw)) if motivo_raw is not None else None,
            recibido_en=datetime.fromisoformat(str(row["recibido_en"])),
        )

    @staticmethod
    def _row_to_episodio(row: sqlite3.Row) -> EpisodioPaciente:
        def _dt(col: str) -> datetime | None:
            val = row[col]
            return datetime.fromisoformat(str(val)) if val is not None else None

        tipo_cierre_raw = row["tipo_cierre"]
        return EpisodioPaciente(
            paciente_id=str(row["paciente_id"]),
            episodio=int(row["episodio"]),
            estado=EstadoEpisodio(str(row["estado"])),
            llegada_en=datetime.fromisoformat(str(row["llegada_en"])),
            ultimo_evento_en=datetime.fromisoformat(str(row["ultimo_evento_en"])),
            categoria=int(row["categoria"]) if row["categoria"] is not None else None,
            triage_en=_dt("triage_en"),
            triage_event_id=(
                str(row["triage_event_id"]) if row["triage_event_id"] is not None else None
            ),
            atencion_en=_dt("atencion_en"),
            box_evento=str(row["box_evento"]) if row["box_evento"] is not None else None,
            cierre_en=_dt("cierre_en"),
            tipo_cierre=TipoEvento(str(tipo_cierre_raw)) if tipo_cierre_raw is not None else None,
            escalada_a=int(row["escalada_a"]) if row["escalada_a"] is not None else None,
            estado_box=EstadoBox(str(row["estado_box"])),
            box=str(row["box"]) if row["box"] is not None else None,
        )

    @staticmethod
    def _read_asignacion(conn: sqlite3.Connection, clave: str) -> AsignacionBoxRegistro | None:
        row = conn.execute(
            """
            SELECT clave, paciente_id, episodio, estado, box,
                   total_intentos, ultimo_error, en_curso_desde
            FROM asignacion_box WHERE clave = ?;
            """,
            (clave,),
        ).fetchone()
        if row is None:
            return None
        en_curso = row["en_curso_desde"]
        return AsignacionBoxRegistro(
            clave=str(row["clave"]),
            paciente_id=str(row["paciente_id"]),
            episodio=int(row["episodio"]),
            estado=str(row["estado"]),
            box=str(row["box"]) if row["box"] is not None else None,
            total_intentos=int(row["total_intentos"]),
            ultimo_error=str(row["ultimo_error"]) if row["ultimo_error"] is not None else None,
            en_curso_desde=(
                datetime.fromisoformat(str(en_curso)) if en_curso is not None else None
            ),
        )

    @staticmethod
    def _read_box_activo(conn: sqlite3.Connection, box: str) -> AsignacionBoxRegistro | None:
        row = conn.execute(
            """
            SELECT clave FROM asignacion_box
            WHERE estado = 'BOX_ASIGNADO' AND box = ?
            LIMIT 1;
            """,
            (box,),
        ).fetchone()
        if row is None:
            return None
        return RepositorioSQLite._read_asignacion(conn, str(row["clave"]))

    @staticmethod
    def _read_intentos(conn: sqlite3.Connection, clave: str) -> list[IntentoAsignacionRegistro]:
        rows = conn.execute(
            """
            SELECT clave, numero_intento, resultado, codigo_http, latencia_ms, box, creado_en
            FROM intento_asignacion
            WHERE clave = ?
            ORDER BY numero_intento ASC, id ASC;
            """,
            (clave,),
        ).fetchall()
        return [
            IntentoAsignacionRegistro(
                clave=str(row["clave"]),
                numero_intento=int(row["numero_intento"]),
                resultado=EstadoIntentoCamas(str(row["resultado"])),
                codigo_http=int(row["codigo_http"]) if row["codigo_http"] is not None else None,
                latencia_ms=int(row["latencia_ms"]),
                box=str(row["box"]) if row["box"] is not None else None,
                creado_en=datetime.fromisoformat(str(row["creado_en"])),
            )
            for row in rows
        ]
