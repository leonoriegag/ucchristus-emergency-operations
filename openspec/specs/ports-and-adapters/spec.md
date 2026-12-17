# ports-and-adapters Specification

## Purpose

Defines the hexagonal port boundaries, external bed-system adapter contract, and deterministic test doubles so the emergency triage domain and use cases remain decoupled from HTTP, SQLite, and wall-clock infrastructure.

## Requirements

### Requirement: Pure domain boundary isolation
The domain layer SHALL define all external dependency contracts (`Repositorio`, `ConectorCamas`, `Reloj`) without importing or depending on `FastAPI`, `sqlite3`, `httpx`, or wall-clock time functions.

#### Scenario: Automated import check passes on domain package
- **WHEN** the domain package modules are inspected for imports and wall-clock calls
- **THEN** no module in the domain package imports `fastapi`, `sqlite3`, `httpx`, or invokes `datetime.now()`

### Requirement: Bed system port aligned with available contract
The bed-system port SHALL model only the operations defined by the bed-system contract (`POST /asignar` with `{"paciente_id", "clave"}` returning `{"paciente_id", "box"}`, and `GET /estado` listing assignments) and SHALL NOT require uncontracted operations such as box release.

#### Scenario: Successful single-attempt bed assignment
- **WHEN** the bed-system adapter sends `POST /asignar` with `paciente_id` and `clave` and receives HTTP 200 with a valid `box`
- **THEN** the adapter returns an `ok` outcome containing the assigned `box`, HTTP status `200`, and measured `latencia_ms`

#### Scenario: Reading current bed assignments
- **WHEN** the bed-system adapter queries `GET /estado`
- **THEN** the adapter returns the list of recorded assignments keyed by `clave`, `paciente_id`, and `box`

#### Scenario: Bed-system status query fails
- **WHEN** `GET /estado` times out, fails to connect, returns a non-200 status, or returns invalid JSON
- **THEN** the adapter raises a port-level `ErrorConectorCamas` instead of leaking raw HTTP client exceptions

### Requirement: Structured failure and latency classification in bed adapter
The bed-system adapter SHALL enforce the configured per-attempt timeout and classify every external call outcome into one of `ok`, `timeout`, `error_conexion`, `http_503`, `http_5xx`, `http_4xx`, or `respuesta_invalida`.

#### Scenario: Per-attempt timeout exceeded
- **WHEN** the bed-system endpoint does not respond within `CAMAS_TIMEOUT_SEG`
- **THEN** the adapter aborts the attempt and returns a `timeout` outcome with measured `latencia_ms`

#### Scenario: HTTP 503 and other HTTP error responses
- **WHEN** the bed-system endpoint responds with HTTP `503`, another `5xx`, or a `4xx` status code
- **THEN** the adapter classifies the outcome as `http_503`, `http_5xx`, or `http_4xx` respectively and records `codigo_http`

#### Scenario: Malformed, incomplete, or mismatched HTTP 200 payload
- **WHEN** the bed-system endpoint responds with HTTP `200` but omits `box`, returns invalid JSON, or returns a `paciente_id` that does not match the request
- **THEN** the adapter classifies the outcome as `respuesta_invalida`

### Requirement: Deterministic test doubles for failure-mode and use-case testing
The test suite SHALL provide substitute adapters and transport doubles capable of simulating success, latency, timeouts, HTTP errors, invalid responses, and late post-timeout responses without network or disk I/O.

#### Scenario: Late response after client timeout preserves idempotency
- **WHEN** a test double simulates a timeout on the first attempt while recording the assignment for `clave` on the server side, followed by a retry with the same `clave`
- **THEN** the second attempt returns the same `box` without creating a duplicate assignment

#### Scenario: Use cases execute with substitute adapters only
- **WHEN** an application use case is invoked with in-memory `Repositorio`, fake `ConectorCamas`, and fixed `Reloj` doubles
- **THEN** it completes deterministically without opening SQLite connections, making HTTP calls, or reading the system clock
