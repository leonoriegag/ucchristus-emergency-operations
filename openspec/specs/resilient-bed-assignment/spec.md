# resilient-bed-assignment Specification

## Purpose

Applies the R5 retry policy when requesting a box from the simulated bed system: per-attempt timeout, limited retries on transient failures, a stable idempotency `clave`, and an append-only record of every HTTP attempt without changing episode lifecycle.

## Requirements

### Requirement: Immediate success uses a single attempt
The system SHALL request a box from the bed system with the provided `paciente_id` and `clave`. When the first attempt returns `ok` with a non-empty `box`, the system MUST NOT send further requests for that command.

#### Scenario: First attempt succeeds
- **WHEN** a resilient assignment command is executed and the first bed-system attempt returns `ok` with a `box`
- **THEN** exactly one attempt is recorded with `resultado` `ok`, the command result is successful, and the returned `box` matches the bed-system response

### Requirement: Transient failures retry up to the configured budget
The system SHALL retry bed-system outcomes `timeout`, `error_conexion`, `http_503`, and `http_5xx` until success or until total attempts equal `1 + CAMAS_REINTENTOS_MAX` (default three). Retries MUST use the same `clave` and `paciente_id`. There SHALL be no delay between attempts.

#### Scenario: Two 503 responses then success
- **WHEN** the bed system returns HTTP 503 twice and then HTTP 200 with a `box`, and `CAMAS_REINTENTOS_MAX` is `2`
- **THEN** three attempts are recorded with the same `clave`, the last `resultado` is `ok`, and the command result is successful

#### Scenario: Timeout then success
- **WHEN** the first attempt is `timeout` and the second is `ok` with a `box`
- **THEN** two attempts are recorded with the same `clave` and the command result is successful

#### Scenario: Connection error then success
- **WHEN** the first attempt is `error_conexion` and the second is `ok` with a `box`
- **THEN** two attempts are recorded with the same `clave` and the command result is successful

#### Scenario: Retry budget exhausted on timeout
- **WHEN** three consecutive attempts are `timeout` and `CAMAS_REINTENTOS_MAX` is `2`
- **THEN** exactly three attempts are recorded, the command result is not successful, and `ultimo` outcome is `timeout`

#### Scenario: Retry budget exhausted on HTTP 5xx
- **WHEN** three consecutive attempts are `http_5xx` and `CAMAS_REINTENTOS_MAX` is `2`
- **THEN** exactly three attempts are recorded, the command result is not successful, and no fourth request is sent

#### Scenario: Zero extra retries
- **WHEN** `CAMAS_REINTENTOS_MAX` is `0` and the first attempt is `http_503`
- **THEN** exactly one attempt is recorded and the command result is not successful

### Requirement: Permanent failures are not retried
The system SHALL NOT retry `http_4xx` or `respuesta_invalida` (including HTTP 200 without a usable `box`).

#### Scenario: HTTP 4xx stops immediately
- **WHEN** the first attempt is `http_4xx`
- **THEN** no further bed-system request is sent and exactly one attempt is recorded with `resultado` `http_4xx`

#### Scenario: Invalid success payload stops immediately
- **WHEN** the first attempt is `respuesta_invalida`
- **THEN** no further bed-system request is sent and the command result is not successful

#### Scenario: Timeout then HTTP 4xx stops
- **WHEN** the first attempt is `timeout` and the second is `http_4xx`
- **THEN** exactly two attempts are recorded and no third request is sent

### Requirement: Each HTTP attempt is persisted after the call
The system SHALL persist one `intento_asignacion` row per bed-system HTTP attempt after that attempt completes, including `clave`, append-only contiguous `numero_intento` per `clave` (first attempt is `1`; later commands continue from the current maximum), `resultado`, `codigo_http`, `latencia_ms`, `box` when present, and operational `creado_en`. `asignacion_box.total_intentos` MUST equal the number of persisted attempt rows for that `clave`. A parent `asignacion_box` row MUST exist for that `clave` before the first attempt row is stored.

#### Scenario: Three attempts yield three audit rows
- **WHEN** a command performs three HTTP attempts
- **THEN** three `intento_asignacion` rows exist for the `clave` with contiguous `numero_intento` values, and `asignacion_box.total_intentos` equals the number of persisted rows for that `clave`

#### Scenario: Second command appends rather than resetting attempt numbers
- **WHEN** a resilient assignment command already persisted three attempts for a `clave` and a second command performs two more HTTP attempts on the same `clave`
- **THEN** five `intento_asignacion` rows exist with `numero_intento` `1` through `5`, and `asignacion_box.total_intentos` equals `5`

#### Scenario: Parent assignment row is created when missing
- **WHEN** a command runs for a `clave` that has no `asignacion_box` row and the referenced `paciente` exists
- **THEN** an `asignacion_box` row is stored with that `clave`, `paciente_id`, `episodio`, `estado` `EN_CURSO`, and null `box`

### Requirement: Bed-system HTTP runs outside write transactions
The system SHALL NOT hold a SQLite write transaction open while calling the bed system. Attempt persistence SHALL use a short write transaction after each HTTP attempt returns.

#### Scenario: External call is not inside a write transaction
- **WHEN** a resilient assignment command invokes the bed-system port
- **THEN** that invocation occurs with no open write transaction, and the matching `intento_asignacion` row is committed only after the invocation returns

### Requirement: Episode lifecycle is unchanged by the resilient call
The resilient assignment command SHALL NOT transition episode clinical state or `estado_box` to `BOX_ASIGNADO` or `PENDIENTE_DE_BOX`, SHALL NOT emit `pendiente_de_box` or `inconsistencia_camas` alerts, and SHALL NOT expose `POST /asignaciones-box`.

#### Scenario: Successful box from beds does not close the assignment
- **WHEN** the bed system returns `ok` with a `box`
- **THEN** the command result includes that `box`, `asignacion_box.box` remains null, and the patient episode row is unmodified

#### Scenario: Assignment HTTP API is not added
- **WHEN** a client sends `POST /asignaciones-box` to `urgencia`
- **THEN** the service does not accept the command as implemented by this capability (route remains absent; HTTP 404)

### Requirement: Persistence integrity errors are classified
The system SHALL map a missing `paciente` foreign key on the assignment parent insert to application error `paciente_desconocido`. The system SHALL map a unique conflict on `(paciente_id, episodio)` for a different `clave` to application error `conflicto_episodio`. The system SHALL map reuse of an existing `clave` with a mismatched `paciente_id` or `episodio` to application error `conflicto_clave`. The system MUST NOT report a unique episode conflict as `paciente_desconocido`. These codes apply only to assignment-parent persistence, not to unrelated SQLite integrity failures (for example `evento_recibido`).

#### Scenario: Missing patient is paciente_desconocido
- **WHEN** a command runs for a `paciente_id` that has no `paciente` row
- **THEN** the command fails with `codigo` `paciente_desconocido` and no bed-system request is sent

#### Scenario: Second clave for the same episode is conflicto_episodio
- **WHEN** an `asignacion_box` row already exists for `(paciente_id, episodio)` and a command runs with a different `clave`
- **THEN** the command fails with `codigo` `conflicto_episodio`, no bed-system request is sent, and the existing parent row is unchanged

#### Scenario: Same clave with a different patient or episode is conflicto_clave
- **WHEN** an `asignacion_box` row already exists for a `clave` and a command runs with that `clave` but a different `paciente_id` or `episodio`
- **THEN** the command fails with `codigo` `conflicto_clave`, no bed-system request is sent, and the existing parent row is unchanged

### Requirement: The command refuses an already-open write transaction
The resilient assignment command SHALL NOT be invoked while its `Repositorio` is already inside `ejecutar_en_transaccion`. Callers (`HU-05-02`) MUST open only the short reserve/close transactions around this command, never around it.

#### Scenario: Nested write transaction is rejected
- **WHEN** the command is executed on a repository whose write transaction is already open
- **THEN** the command fails with `codigo` `transaccion_abierta` and the bed-system port is not invoked

### Requirement: Attempt persistence failure stops further HTTP
If persisting an `intento_asignacion` row fails after an HTTP attempt returns, the system SHALL NOT send further bed-system requests for that command. Previously committed attempt rows MUST remain.

#### Scenario: Persist failure aborts remaining retries
- **WHEN** the first HTTP attempt is retryable and its audit row is stored, and persisting the second attempt raises
- **THEN** no third bed-system request is sent and the first audit row remains
