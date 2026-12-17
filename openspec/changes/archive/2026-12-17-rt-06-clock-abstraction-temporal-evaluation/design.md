# Design

## Context

See `proposal.md` for motivation and scope. Currently:
- `src/urgencia/dominio/puertos.py` defines `Reloj` (`ahora() -> datetime`) and `Repositorio` (`ejecutar_en_transaccion`, `obtener_reloj_dominio`, `actualizar_reloj_dominio`).
- `src/urgencia/dominio/evaluacion.py` provides pure `evaluar_estado_temporal(...) -> ResultadoEvaluacionTemporal`, accepting an explicit `referencia: datetime` without touching wall-clock time or SQLite.
- `src/urgencia/infraestructura/reloj.py` provides `RelojSistema`, and `tests/dobles.py` provides `RelojFijo`.
- `src/urgencia/api/app.py` initializes `UrgenciaConfig` and SQLite migrations, but does not yet wire `Reloj`.
- `src/urgencia/infraestructura/persistencia/migraciones/001_inicial.sql` already defines `sistema.reloj_de_dominio`, `paciente.escalada_a`, `cambio_estado`, and `alerta` (with `clave_dedup UNIQUE`).

## Goals / Non-Goals

**Goals:**
- Resolve Alignment Point #1 (`docs/backend-standards.md`): keep `GET` endpoints strictly read-only while enabling event-independent temporal evaluation via an injectable `Reloj` and an atomic application use case.
- Extend `Repositorio` and `RepositorioSQLite` (plus `RepositorioEnMemoria`) with the exact methods required to load `EN_COLA` episodes, existing `tiempo_excedido` dedup keys, last `saturacion` timestamp, and persist `ResultadoEvaluacionTemporal` atomically.
- Wire `Reloj` injection into `create_app(config=..., reloj=...)` (`app.state.reloj`).
- Document the Time-Source Matrix (event time vs. operational time) in `docs/backend-standards.md`.

**Non-Goals:**
- Background periodic scheduler / asyncio loop (`HU-09`).
- HTTP ingestion (`POST /eventos`), queue (`GET /cola`), or alerts (`GET /alertas`) route implementations (`HU-01`–`HU-04`).
- External bed-system HTTP orchestration (`HU-05`).

## Decisions

### 1. Application-Layer Temporal Evaluation Use Case (`ejecutar_evaluacion_temporal`)
- **Decision**: Create `src/urgencia/aplicacion/evaluacion_temporal.py` exposing `ejecutar_evaluacion_temporal(repositorio: Repositorio, reloj: Reloj, tiempos_objetivo: TiemposObjetivo, *, umbral_saturacion_c3: int = 5, ventana_saturacion_min: int = 60, referencia: datetime | None = None) -> ResultadoEvaluacionOperativa`.
- **Rationale**: Separates orchestration and transaction boundaries (`aplicacion/`) from pure domain rules (`dominio/evaluacion.py`). Both future `HU-09` periodic workers and deterministic unit/integration tests invoke this single use case.
- **Alternatives considered**:
  - *Evaluating lazily inside `GET /cola`*: Rejected because it violates read-only `GET` semantics and Alignment Point #1.
  - *Putting SQLite queries directly in `evaluacion_temporal.py`*: Rejected to preserve hexagonal architecture (`aplicacion/` depends only on `Repositorio` protocol).

### 2. Monotonic `reloj_de_dominio` vs. Independent `ahora_operativo`
- **Decision**: `reloj_de_dominio` is updated only when accepted events are persisted, using `max(current, event.fecha_hora)` so historical/out-of-order timestamps never move it backward. `ahora_operativo` comes strictly from `reloj.ahora()` (naive local `datetime`).
- **Rationale**: Keeps dataset replay (`05_urgencia/eventos.jsonl`) deterministic while allowing SLA timers, escalations, saturation cooldowns, and retries to advance in real/simulated operational time even when no events arrive.

### 3. Idempotent Persistence of `ResultadoEvaluacionTemporal`
- **Decision**: `Repositorio.registrar_evaluacion_temporal(resultado: ResultadoEvaluacionTemporal)` executes inside `ejecutar_en_transaccion` to:
  1. Update `paciente.escalada_a` and insert `cambio_estado` (`tipo='escalamiento'`, `causa_tipo='tiempo'`) only when `escalada_a IS NULL` (conditional update prevents double escalation).
  2. Insert `alerta` rows (`tiempo_excedido`, `saturacion`) using `INSERT OR IGNORE` on `clave_dedup` so concurrent or repeated cycles never fail or duplicate alerts.
- **Rationale**: Guarantees idempotency across service restarts and repeated evaluation cycles without requiring distributed locks.

### 4. Clock Injection in FastAPI App Factory
- **Decision**: Extend `create_app(config: UrgenciaConfig | None = None, reloj: Reloj | None = None) -> FastAPI` to store `app.state.reloj = reloj or RelojSistema()`.
- **Rationale**: Allows `TestClient` integration tests to inject `RelojFijo` cleanly without monkeypatching `datetime.now()`.

## Risks / Trade-offs

- **[Risk] `EpisodioPaciente` mapping between SQLite `paciente` rows and domain models** → Mitigate by keeping the row-to-`EpisodioPaciente` mapper explicit and typed in `RepositorioSQLite`, tested against `001_inicial.sql`.
- **[Risk] Minute-precision mismatch between `RelojSistema.ahora()` (microseconds) and `YYYY-MM-DDTHH:MM` persisted timestamps** → Mitigate by normalizing persisted `emitida_en`/`registrado_en` to `timespec="minutes"` while preserving exact `timedelta` comparison in `evaluar_estado_temporal`.
