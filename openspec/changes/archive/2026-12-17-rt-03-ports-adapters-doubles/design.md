# Design

## Context

See `proposal.md` for motivation. Currently, `src/urgencia/dominio/__init__.py` and `src/urgencia/aplicacion/__init__.py` are empty package markers, `src/urgencia/infraestructura/persistencia/bd.py` provides SQLite connection/transaction helpers (`abrir_conexion`, `transaccion_escritura`), and `src/urgencia/infraestructura/camas/__init__.py` is empty. `RT-03` establishes the port contracts in `dominio/puertos.py`, concrete adapters in `infraestructura/`, and deterministic doubles in `tests/` before `RT-04` (domain state machine) and `HU-01`..`HU-09` are implemented.

## Goals / Non-Goals

**Goals:**
- Define `Repositorio`, `ConectorCamas`, and `Reloj` as `typing.Protocol` interfaces in `src/urgencia/dominio/puertos.py` with zero infrastructure imports.
- Implement `ConectorCamasHTTP` using synchronous `httpx.Client` with injectable `httpx.BaseTransport` so `httpx.MockTransport` can test every network/HTTP failure mode deterministically.
- Implement `RelojSistema` and a base `RepositorioSQLite` adapter wired to `bd.py` (`BEGIN IMMEDIATE` transactions).
- Provide reusable test doubles (`RelojFijo`, `RepositorioEnMemoria`, `ConectorCamasFalso`, and `MockTransport` builders) covering success, latency, timeout, HTTP 4xx/5xx/503, invalid body, and late post-timeout responses.

**Non-Goals:**
- Implementing domain state-machine transitions (`RT-04`), wait-time/escalation/saturation rules (`RT-06`, `HU-02`..`HU-04`), or retry/three-phase box-assignment orchestration (`HU-05`).
- Adding new HTTP routes to `urgencia` or `simulador_camas` (covered by `HU-01`..`HU-08` and `HU-07`).

## Decisions

### D1: Use `typing.Protocol` instead of `abc.ABC` for ports
- **Rationale**: Structural typing (`Protocol`) lets concrete adapters and test doubles satisfy ports without inheritance coupling, keeps `dominio/puertos.py` minimal, and works seamlessly with `mypy`/`pyright`/runtime type checking.
- **Alternative considered**: `abc.ABC` — rejected because it forces test doubles to inherit from domain base classes and adds boilerplate.

### D2: Inject `httpx.BaseTransport | None` into `ConectorCamasHTTP`
- **Rationale**: Passing `transport` directly to `httpx.Client(base_url=..., timeout=..., transport=transport)` allows `tests/conector/` to use `httpx.MockTransport` for realistic HTTP parsing, timeout exceptions, and latency/late-response simulation without monkeypatching `httpx.Client` or starting a live Uvicorn server.
- **Alternative considered**: Mocking `httpx.Client.post` with `unittest.mock` — rejected because it bypasses real `httpx` serialization, status handling, and timeout mechanics.

### D3: Single-attempt semantics in `ConectorCamas.asignar_box`
- **Rationale**: Keeping `ConectorCamasHTTP.asignar_box` as a single HTTP attempt (`CAMAS_TIMEOUT_SEG` timeout, returning `ResultadoAsignacionCamas`) allows the application layer (`HU-05-01` / `HU-05-02`) to own retry loops, `intento_asignacion` persistence, and three-phase transaction boundaries (`Reserve -> Call outside TX -> Close`), ensuring external HTTP calls never run inside SQLite write transactions.
- **Alternative considered**: Embedding the retry loop inside `ConectorCamasHTTP` — rejected because each attempt must be recorded in `intento_asignacion` and coordinated with `asignacion_box` state.

### D4: Minimal incremental `Repositorio` surface for `RT-03`
- **Rationale**: `Repositorio` in `RT-03` defines the unit-of-work/transaction boundary and domain-clock/health primitives needed now, while episode/event/alert/assignment methods will be added cleanly as `HU-01`..`HU-05` land. Both `RepositorioSQLite` and `RepositorioEnMemoria` implement this contract and verify atomic rollback.
- **Alternative considered**: Specifying all 20+ future repository methods upfront — rejected as premature speculation before `RT-04` and `HU-01` finalize domain entity signatures.

## Risks / Trade-offs

- **[Risk] Test doubles diverge from `RepositorioSQLite` or `ConectorCamasHTTP` behavior** → **Mitigation**: Run shared contract/behavior assertions against both `RepositorioEnMemoria` and `RepositorioSQLite`, and test `ConectorCamasHTTP` via `httpx.MockTransport` rather than bypassing HTTP serialization.
- **[Risk] Simulated latency slows down unit test suite** → **Mitigation**: `ConectorCamasFalso` and `MockTransport` simulate timeouts via `httpx.ReadTimeout` / virtual clock hooks and only use sub-millisecond delays when testing `latencia_ms` measurement.
