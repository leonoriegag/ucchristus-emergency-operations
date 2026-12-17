# Proposal

## Why

The Emergency Triage & Bed Assignment Service (`urgencia`) needs explicit port interfaces and deterministic test doubles before implementing domain state machines (`RT-04`), temporal evaluation (`RT-06`), event ingestion (`HU-01`), and resilient bed assignment (`HU-05`). Without these boundaries, domain rules and use cases would couple directly to `FastAPI`, `sqlite3`, `httpx`, and the system wall clock, preventing fast, deterministic unit and failure-mode testing.

## What Changes

- Define pure domain port interfaces (`Repositorio`, `ConectorCamas`, `Reloj`) and port-level DTOs/enums in `src/urgencia/dominio/puertos.py` with zero framework, database, HTTP, or wall-clock dependencies.
- Implement concrete infrastructure adapters:
  - `RelojSistema` in `src/urgencia/infraestructura/reloj.py` for operational wall-clock timestamps.
  - `ConectorCamasHTTP` in `src/urgencia/infraestructura/camas/conector_http.py` wrapping synchronous `httpx.Client` with per-attempt timeout, injectable `httpx.BaseTransport`, and structured outcome classification (`ok`, `timeout`, `error_conexion`, `http_503`, `http_5xx`, `http_4xx`, `respuesta_invalida`) aligned with `05_urgencia/sistema_camas_simulado.md`.
  - `RepositorioSQLite` in `src/urgencia/infraestructura/persistencia/repositorio.py` implementing the `Repositorio` port over `abrir_conexion` and `transaccion_escritura` (`BEGIN IMMEDIATE`).
- Provide deterministic in-memory test doubles (`RepositorioEnMemoria`, `ConectorCamasFalso`, `RelojFijo`, and `httpx.MockTransport` helpers) capable of simulating success, latency, timeouts, HTTP 4xx/5xx/503 errors, invalid payloads, and late post-timeout responses.
- Add automated boundary tests verifying `urgencia.dominio` has zero forbidden infrastructure imports and demonstrating use-case execution solely with substitute adapters.

### Out of Scope
- Graphical User Interface (GUI), integration with a real hospital bed system, and user authentication (`[REQUISITO]` from `05_urgencia/` and `user-stories.md`).
- Retry orchestration loops, three-phase box-assignment persistence, and domain state-machine transitions (deferred to `RT-04`, `HU-01`, and `HU-05`).
- Bed release operations (excluded because `05_urgencia/sistema_camas_simulado.md` only defines `POST /asignar` and `GET /estado`; `[DECISIÓN]` D10).

### Open Architectural Alignment Points
- **Temporal Evaluation (`docs/backend-standards.md` § Open Point 1)**: `RT-03` defines `Reloj` as an injectable operational-clock port without embedding evaluation scheduling inside it, keeping both lazy evaluation (`D6`) and autonomous periodic evaluation (`HU-09`) compatible without changing port contracts.
- **Box Assignment Trigger & Recovery (`docs/backend-standards.md` § Open Point 2)**: `ConectorCamas` exposes atomic single-attempt `asignar_box(paciente_id, clave)` and `consultar_estado()` operations, allowing `HU-05-01`/`HU-05-02` to orchestrate retries and recovery outside SQLite transactions.

## Capabilities

### New Capabilities
- `ports-and-adapters`: Pure domain port contracts (`Repositorio`, `ConectorCamas`, `Reloj`), concrete infrastructure adapters (`RepositorioSQLite`, `ConectorCamasHTTP`, `RelojSistema`), and deterministic test doubles for offline and failure-mode verification.

### Modified Capabilities
- None.

## Impact

- **Code**: `src/urgencia/dominio/puertos.py`, `src/urgencia/infraestructura/reloj.py`, `src/urgencia/infraestructura/camas/conector_http.py`, `src/urgencia/infraestructura/persistencia/repositorio.py`.
- **Tests**: `tests/unitarios/test_puertos_y_dobles.py`, `tests/conector/test_conector_camas.py`, and shared fake/double helpers in `tests/`.
- **Dependencies**: Uses already-installed `httpx` 0.28 and Python 3.12 stdlib (`typing.Protocol`, `sqlite3`, `datetime`). No new external packages required.
