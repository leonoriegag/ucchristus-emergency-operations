# Design

## Context

`RT-01` (project skeleton), `RT-02` (SQLite persistence & migrations), and `RT-03` (ports, bed connector, and test doubles) are complete. Currently `src/urgencia/dominio/` contains only `puertos.py` and `__init__.py`. See `proposal.md` for motivation and `specs/pure-domain-state-machine/spec.md` for normative behavior.

## Goals / Non-Goals

**Goals:**
- Implement a 100% pure, deterministic domain core in `src/urgencia/dominio/` (`modelos.py`, `estados.py`, `reglas.py`, `evaluacion.py`) using only Python 3.12 standard library types.
- Centralize all episode state transitions, rejection codes, SLA targets, escalation, queue sorting, and C3 saturation logic in one place so downstream use cases (`HU-01`–`HU-05`, `RT-06`) never duplicate rules.
- Achieve `>= 90%` unit test coverage on `urgencia.dominio` with TDD.

**Non-Goals:**
- Wiring FastAPI routes, Pydantic request/response schemas, SQLite repository queries, or background schedulers.
- Reading environment variables or JSON files (`tiempos_objetivo.json`) directly inside `dominio/`.

## Decisions

1. **Stdlib `dataclass(frozen=True, slots=True)` + `StrEnum` in `dominio/` instead of Pydantic:**
   - *Rationale:* Keeps `dominio/` completely decoupled from third-party/framework libraries while preserving full static type safety. Pydantic v2 remains at the `api/` and `config.py` boundaries.
   - *Alternative considered:* Using Pydantic `BaseModel` in `dominio/`. Rejected to keep the core pure and lightweight.

2. **Pure value-returning `aplicar_evento(episodio, evento) -> ResultadoTransicion` instead of in-place mutation or exceptions:**
   - *Rationale:* Returning a new immutable `EpisodioPaciente` plus a `CambioEstadoDominio` (or `aceptado=False` with `MotivoRechazo`) makes state transitions side-effect-free, trivially testable, and straightforward for `aplicacion/` to persist atomically inside `BEGIN IMMEDIATE` transactions.
   - *Alternative considered:* Raising domain exceptions for rejected transitions. Rejected because rejections are normal audited outcomes (`evento_recibido.resultado = 'rechazado'`) rather than exceptional control flow.

3. **Explicit validation precedence in `aplicar_evento`:**
   - *Order:* (1) Payload shape/values (`payload_invalido`) → (2) Missing patient (`paciente_desconocido`) or open-episode arrival (`llegada_repetida`) → (3) Per-patient timestamp monotonicity (`tiempo_no_monotonico` when `fecha_hora < ultimo_evento_en`) → (4) State transition table (`transicion_invalida`).
   - *Rationale:* Ensures a repeated `llegada` on an open episode always yields `llegada_repetida` (not generic `transicion_invalida`), matching `architecture.md` §6.2 and `ejemplos_aceptacion.json` (`EV-0111`).

4. **Explicit `referencia: datetime` and `TiemposObjetivo` parameters in `reglas.py` and `evaluacion.py`:**
   - *Rationale:* Resolving Alignment Point #1 for the domain layer, `evaluar_estado_temporal` and `ordenar_cola` take `referencia: datetime` and configuration value objects as explicit arguments. Neither `POST /eventos`, read-only `GET /cola`, nor future `RT-06` periodic evaluation calls `datetime.now()` inside `dominio/`.

5. **Non-mutating `evaluar_estado_temporal`:**
   - *Rationale:* Given `EN_COLA` episodes, `referencia`, `tiempos_objetivo`, and `ultima_saturacion_en` (plus already-emitted `tiempo_excedido` episode keys or a flag), `evaluar_estado_temporal` returns `ResultadoEvaluacionTemporal` containing only newly triggered escalations, SLA alerts, and an optional saturation alert. Callers decide whether to persist them (in `POST /eventos` or `RT-06`) or compute read-only queue views (`GET /cola`).

## Risks / Trade-offs

- **[Timezone-aware vs. naive `datetime` mismatch]** → Guard against timezone-aware `datetime` inputs at domain boundaries (reject with `payload_invalido` or `ValueError` in helpers) so naive local `YYYY-MM-DDTHH:MM` comparisons never raise `TypeError`.
- **[Wait-time truncation vs. exact minutes]** → Challenge timestamps use minute resolution (`YYYY-MM-DDTHH:MM`). Computing `int((referencia - triage_en).total_seconds() // 60)` (or `timedelta` comparison) avoids floating-point drift; using exact `timedelta` comparison for `>` thresholds and integer minutes for display ensures consistency.
