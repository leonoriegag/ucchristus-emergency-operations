# Data Model Documentation

This document describes the domain state machines, SQLite database schema, integrity constraints, and entity relationships for the **Emergency Triage & Bed Assignment Service** (`urgencia`).

## Domain State Machines

### 1. Episode Lifecycle (`paciente.estado`)
Models business rule R1 (`llegada` -> `triage` -> `inicio_atencion` -> `alta` / `hospitalizacion`):

| State | Meaning | Valid Incoming Events |
|---|---|---|
| *(no open episode)* | New patient or previous episode is `CERRADO` (re-entry allowed) | `llegada` -> `REGISTRADO` |
| `REGISTRADO` | Arrival accepted; awaiting triage | `triage` (category `1`–`5`) -> `EN_COLA` |
| `EN_COLA` | Triaged and waiting for care; **only state shown in the queue** | `inicio_atencion` (with `box`) -> `EN_ATENCION`; `alta` / `hospitalizacion` -> `CERRADO` |
| `EN_ATENCION` | Care started (`inicio_atencion` accepted) | `alta` / `hospitalizacion` -> `CERRADO` |
| `CERRADO` | Terminal state of the episode (`alta` or `hospitalizacion`) | `llegada` (opens a new episode) |

### 2. Patient Box State (`paciente.estado_box`)
Models rules R5 and R6 independently of the episode lifecycle (a patient in `PENDIENTE_DE_BOX` or `BOX_ASIGNADO` remains `EN_COLA` until `inicio_atencion` arrives):
- `SIN_ASIGNAR`: No box assignment requested yet.
- `PENDIENTE_DE_BOX`: Bed system retries exhausted or non-retryable error; patient stays in queue.
- `BOX_ASIGNADO`: Bed system returned a box for this episode.

---

## Table Descriptions

### 1. `evento_recibido`
Append-only audit log of every event received (one row per reception). Source of truth for input events.

**Fields:**
- `id`: INTEGER (Primary Key, auto-increment arrival sequence)
- `event_id`: TEXT (Event identifier from payload, or synthetic `INVALID:<uuid4>` when unparseable/missing)
- `paciente_id`: TEXT (Nullable; patient identifier, kept without a DB-level FK so rejected/unparseable events can be audited append-only)
- `episodio`: INTEGER (Nullable; populated when the event is accepted into an episode)
- `tipo`: TEXT (Event type: `llegada`, `triage`, `inicio_atencion`, `alta`, `hospitalizacion`)
- `fecha_hora`: TEXT (Domain timestamp `YYYY-MM-DDTHH:MM`)
- `categoria`: INTEGER (Nullable; triage category `1`–`5`)
- `box`: TEXT (Nullable; box reported in `inicio_atencion`)
- `payload_json`: TEXT (Raw JSON payload preserved for audit)
- `payload_hash`: TEXT (Canonical hash to detect `duplicado` vs `duplicado_inconsistente`)
- `resultado`: TEXT (`aceptado`, `duplicado`, `rechazado`)
- `motivo_codigo`: TEXT (Nullable; stable rejection code, e.g., `paciente_desconocido`, `transicion_invalida`, `llegada_repetida`, `tiempo_no_monotonico`, `payload_invalido`, `duplicado_inconsistente`, `error_procesamiento`)
- `recibido_en`: TEXT (Wall-clock timestamp)

**Constraints:**
- Partial unique index on `evento_recibido(event_id)` where `resultado = 'aceptado' OR (resultado = 'rechazado' AND COALESCE(motivo_codigo, '') != 'duplicado_inconsistente')` (enforces CA3 at DB level while allowing append-only `duplicado` and `duplicado_inconsistente` records).

---

### 2. `paciente`
Current state of each patient's open episode or most recent closed episode.

**Fields:**
- `paciente_id`: TEXT (Primary Key)
- `episodio`: INTEGER (Episode sequence number for the patient, starting at `1`)
- `estado`: TEXT (`REGISTRADO`, `EN_COLA`, `EN_ATENCION`, `CERRADO`)
- `categoria`: INTEGER (Nullable; base triage category `1`–`5`)
- `llegada_en`: TEXT (Domain timestamp of `llegada`)
- `triage_en`: TEXT (Nullable; domain timestamp of `triage`)
- `triage_event_id`: TEXT (Nullable; `event_id` of the `triage` event, used to build the idempotency key)
- `atencion_en`: TEXT (Nullable; domain timestamp of `inicio_atencion`)
- `box_evento`: TEXT (Nullable; informational `box` from `inicio_atencion`)
- `cierre_en`: TEXT (Nullable; domain timestamp of `alta` or `hospitalizacion`)
- `tipo_cierre`: TEXT (Nullable; `alta` or `hospitalizacion`)
- `escalada_a`: INTEGER (Nullable; escalated category if R4 triggered, otherwise `NULL`)
- `ultimo_evento_en`: TEXT (Domain timestamp of last accepted event for monotonicity check)
- `estado_box`: TEXT (`SIN_ASIGNAR`, `PENDIENTE_DE_BOX`, `BOX_ASIGNADO`)
- `box`: TEXT (Nullable; box assigned by the bed system)

---

### 3. `cambio_estado`
Append-only audit trail of every state transition, priority escalation, and box state change.

**Fields:**
- `id`: INTEGER (Primary Key, auto-increment)
- `paciente_id`: TEXT (Foreign Key -> `paciente.paciente_id`)
- `episodio`: INTEGER (Episode number)
- `tipo`: TEXT (`transicion`, `escalamiento`, `box`)
- `desde`: TEXT (Previous state/category)
- `hasta`: TEXT (New state/category)
- `ocurrido_en`: TEXT (Domain timestamp when the condition occurred, e.g., `triage_en + 2 * objetivo`)
- `registrado_en`: TEXT (Domain timestamp of the evaluation/event that recorded it)
- `causa_tipo`: TEXT (`evento`, `tiempo`, `comando`)
- `causa_id`: TEXT (`event_id`, evaluation reference, or command identifier)
- `detalle_json`: TEXT (Additional structured context, including escalation reason)

---

### 4. `alerta`
Operational and clinical alerts emitted by the service.

**Fields:**
- `id`: INTEGER (Primary Key, auto-increment)
- `tipo`: TEXT (`tiempo_excedido`, `saturacion`, `pendiente_de_box`, `inconsistencia_camas`)
- `emitida_en`: TEXT (Domain timestamp when the alert was emitted)
- `desde_en`: TEXT (Domain timestamp when the threshold condition was crossed)
- `paciente_id`: TEXT (Nullable; Foreign Key -> `paciente.paciente_id`; `NULL` for `saturacion`)
- `episodio`: INTEGER (Nullable; `NULL` for `saturacion`)
- `clave_dedup`: TEXT (Unique deduplication key)
- `datos_json`: TEXT (Structured alert payload, e.g., `C3` count for saturation)

**Constraints:**
- Unique constraint on `alerta.clave_dedup` (guarantees at most one `tiempo_excedido` and one `pendiente_de_box` alert per episode).

---

### 5. `asignacion_box`
Tracks box assignment requests per episode, guaranteeing idempotency and single-box-per-episode.

**Fields:**
- `clave`: TEXT (Primary Key; deterministic format `box:{paciente_id}:{triage_event_id}`)
- `paciente_id`: TEXT (Foreign Key -> `paciente.paciente_id`)
- `episodio`: INTEGER (Episode number)
- `estado`: TEXT (`EN_CURSO`, `BOX_ASIGNADO`, `PENDIENTE_DE_BOX`, `ANULADA`)
- `box`: TEXT (Nullable; assigned box identifier)
- `total_intentos`: INTEGER (Cumulative HTTP attempts persisted for this `clave`; incremented by one per `intento_asignacion` row, never reset by a later command)
- `ultimo_error`: TEXT (Nullable; last failure classification)
- `en_curso_desde`: TEXT (Operational timestamp `YYYY-MM-DDTHH:MM:SS`. A lock younger than `ASIGNACION_EN_CURSO_TTL_SEG`, default 30 seconds, blocks a new claim; a lock at least that old can be claimed again.)

**Constraints:**
- Unique constraint on `(paciente_id, episodio)` (at most one assignment record per episode).
- Partial unique index `uq_asignacion_box_box_activo` on `asignacion_box(box) WHERE estado = 'BOX_ASIGNADO' AND box IS NOT NULL`. Only `BOX_ASIGNADO` occupies a label. `EN_CURSO`, `PENDIENTE_DE_BOX`, and `ANULADA` do not.

---

### 6. `intento_asignacion`
Append-only log of every HTTP attempt made to the external bed system.

**Fields:**
- `id`: INTEGER (Primary Key, auto-increment)
- `clave`: TEXT (Foreign Key -> `asignacion_box.clave`)
- `numero_intento`: INTEGER (append-only sequence per `clave`, starting at `1`; later commands continue from the current maximum rather than restarting)
- `resultado`: TEXT (`ok`, `timeout`, `error_conexion`, `http_503`, `http_5xx`, `http_4xx`, `respuesta_invalida`)
- `codigo_http`: INTEGER (Nullable; HTTP status code when received)
- `latencia_ms`: INTEGER (Attempt duration in milliseconds)
- `box`: TEXT (Nullable; box returned on success)
- `creado_en`: TEXT (Wall-clock timestamp)

---

### 7. `sistema`
Single-row table tracking the global domain clock.

**Fields:**
- `id`: INTEGER (Primary Key, fixed `1`)
- `reloj_de_dominio`: TEXT (Highest observed domain timestamp `YYYY-MM-DDTHH:MM`; monotonic, never moves backward)

---

## Entity Relationship Diagram

```mermaid
erDiagram
    paciente {
        TEXT paciente_id PK
        INTEGER episodio
        TEXT estado
        INTEGER categoria
        TEXT llegada_en
        TEXT triage_en
        TEXT triage_event_id
        TEXT atencion_en
        TEXT box_evento
        TEXT cierre_en
        TEXT tipo_cierre
        INTEGER escalada_a
        TEXT ultimo_evento_en
        TEXT estado_box
        TEXT box
    }
    evento_recibido {
        INTEGER id PK
        TEXT event_id
        TEXT paciente_id
        INTEGER episodio
        TEXT tipo
        TEXT fecha_hora
        INTEGER categoria
        TEXT box
        TEXT payload_json
        TEXT payload_hash
        TEXT resultado
        TEXT motivo_codigo
        TEXT recibido_en
    }
    cambio_estado {
        INTEGER id PK
        TEXT paciente_id FK
        INTEGER episodio
        TEXT tipo
        TEXT desde
        TEXT hasta
        TEXT ocurrido_en
        TEXT registrado_en
        TEXT causa_tipo
        TEXT causa_id
        TEXT detalle_json
    }
    alerta {
        INTEGER id PK
        TEXT tipo
        TEXT emitida_en
        TEXT desde_en
        TEXT paciente_id FK
        INTEGER episodio
        TEXT clave_dedup UK
        TEXT datos_json
    }
    asignacion_box {
        TEXT clave PK
        TEXT paciente_id FK
        INTEGER episodio
        TEXT estado
        TEXT box
        INTEGER total_intentos
        TEXT ultimo_error
        TEXT en_curso_desde
    }
    intento_asignacion {
        INTEGER id PK
        TEXT clave FK
        INTEGER numero_intento
        TEXT resultado
        INTEGER codigo_http
        INTEGER latencia_ms
        TEXT box
        TEXT creado_en
    }
    sistema {
        INTEGER id PK
        TEXT reloj_de_dominio
    }

    paciente |o--o{ evento_recibido : "correlates (optional)"
    paciente ||--o{ cambio_estado : "logs"
    paciente ||--o{ alerta : "triggers (optional)"
    paciente ||--o| asignacion_box : "requests"
    asignacion_box ||--o{ intento_asignacion : "executes"
```

## Time & Migration Conventions

- **Domain Time vs. Wall-Clock Time**: `fecha_hora`, `ocurrido_en`, `emitida_en`, `desde_en`, and `reloj_de_dominio` use local domain timestamps (`YYYY-MM-DDTHH:MM`, no timezone). `recibido_en` and `creado_en` record wall-clock operational timestamps. `en_curso_desde` records the operational clock at second precision (`YYYY-MM-DDTHH:MM:SS`).
- **Migrations**: Schema DDL is stored in numbered SQL files under `src/urgencia/infraestructura/persistencia/migraciones/` (e.g., `001_inicial.sql`), applied transactionally at startup and tracked via SQLite `PRAGMA user_version`.
