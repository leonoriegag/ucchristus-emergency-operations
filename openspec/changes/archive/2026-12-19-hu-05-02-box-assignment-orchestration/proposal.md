# Proposal

## Why

`HU-05-01` can retry `POST /asignar` and store `intento_asignacion`, but it never selects a patient, never exposes `POST /asignaciones-box`, and never closes `paciente.estado_box`. Without that orchestration, CA5 and CA6 cannot be proven and a `PENDIENTE_DE_BOX` episode cannot stay in the prioritized queue after the bed system fails (`user-stories.md` HU-05-02, architecture R5/R6, `05_urgencia/sistema_camas_simulado.md`).

## What Changes

- Add `POST /asignaciones-box` (optional `paciente_id`) that assigns **one** eligible `EN_COLA` episode per command.
- When `paciente_id` is omitted, select the first eligible episode using the HU-02 order (`ordenar_cola`: ascending `categoria_efectiva`, descending `espera_min`, ascending `paciente_id`). A provided `paciente_id` targets that patient only.
- Run three phases: short reserve transaction (`asignacion_box.estado = EN_CURSO`), `ejecutar_llamadas_asignacion_resiliente` **outside** any write transaction, then a short close transaction.
- On success, set `paciente.estado_box = BOX_ASIGNADO` and `paciente.box`, keep `estado = EN_COLA`, and append `cambio_estado` with `tipo = box` and `causa_tipo = comando`.
- When retries are exhausted or the outcome is non-retryable, set `PENDIENTE_DE_BOX`, keep the episode in `EN_COLA` with its priority, and emit one `pendiente_de_box` alert (`clave_dedup = pendiente_de_box:{paciente_id}:{episodio}`).
- If the episode leaves `EN_COLA` during the HTTP call, mark `asignacion_box.estado = ANULADA` and do not change the episode lifecycle.
- Reuse `clave = box:{paciente_id}:{triage_event_id}`. A fresh `EN_CURSO` lock (default 30 s on `Reloj.ahora()`) blocks a second command for that episode; an older lock can be claimed again.
- If a later success returns a different `box` for a `clave` that already has one, keep the stored box and emit one `inconsistencia_camas` alert.

### Out of Scope

- Graphical user interface, a real hospital bed system, and user authentication (`05_urgencia/`, `user-stories.md`).
- Calling the bed system from `POST /eventos`, `POST /eventos/lote`, the CLI load, `GET /cola`, `GET /alertas`, or `planificador_temporal.py` (D7, R6).
- Background recovery, late-response reconciliation, and a circuit breaker (`HU-05-04B`, architecture P3). Proving intake during a long outage (`HU-05-04A`).
- A uniqueness constraint on box labels across episodes (`HU-05-03`). The simulator rotates labels and does not report exhaustion or release (D10).
- `GET /metricas` (`HU-05-05`) and `GET /pacientes/{paciente_id}` (`HU-08-01`).
- Changing `ejecutar_llamadas_asignacion_resiliente` retry rules or the simulator contract.

### Architectural Alignment Resolution

- **Open Point 2 (Box Assignment Trigger & Recovery, D7/D9 vs HU-05-02/HU-05-04B)**: **Resolved for the trigger. Still open for recovery.** The challenge does not name who fires assignment (architecture R-2, P1). This change makes `POST /asignaciones-box` the only trigger. Omitting `paciente_id` is the automatic selection; the supervisor does not pick the patient or the box. One command stops after one episode because the simulator exposes no free-capacity signal, so success does not chain the next candidate. Periodic retry of `PENDIENTE_DE_BOX` remains HU-05-04B.
- **Three-phase assignment**: Confirmed. Reserve and close are short `BEGIN IMMEDIATE` transactions. The HU-05-01 call runs only after the reserve transaction commits.

## Capabilities

### New Capabilities

- `box-assignment-orchestration`: Select at most one eligible episode, reserve it, call the resilient bed connector outside a write transaction, and close `estado_box`, audit, and alerts through `POST /asignaciones-box`.

### Modified Capabilities

None. `resilient-bed-assignment` still forbids that use case from closing `estado_box` or exposing the route. `state-change-audit` already requires a `tipo = box` row when `paciente.estado_box` changes. `prioritized-queue-query` stays read-only. This change adds the command that fulfills those requirements.

## Impact

- **Code:** `src/urgencia/aplicacion/asignar_box.py` (new); `src/urgencia/api/rutas/asignaciones.py` (new) registered in `src/urgencia/api/app.py`; `src/urgencia/api/esquemas.py`; `src/urgencia/api/errores.py`; `src/urgencia/dominio/puertos.py`; `src/urgencia/infraestructura/persistencia/repositorio.py`; `src/urgencia/config.py` (`ASIGNACION_EN_CURSO_TTL_SEG`, default 30).
- **API:** New `POST /asignaciones-box` on `urgencia` (201 `asignado`, 200 `asignado` or `pendiente_de_box`, 409, 422, 400). Consumes the existing simulator `POST /asignar` only through HU-05-01. `docs/api-spec.yml` gains the `episodio_ya_no_en_cola` 409.
- **Data:** No new tables or columns. Writes `paciente.estado_box` / `box`, `asignacion_box` close fields, `cambio_estado`, and `alerta`. Does not move `sistema.reloj_de_dominio`.
- **Docs:** `docs/api-spec.yml`, `docs/development_guide.md`, and Open Point 2 in `docs/backend-standards.md`.
- **Dependencies:** HU-02 (`ordenar_cola`), HU-05-01 (`ejecutar_llamadas_asignacion_resiliente`), HU-07 (simulator). HU-05-03 is not required to ship this command.
