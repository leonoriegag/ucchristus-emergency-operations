# Design

## Context

See `proposal.md` for motivation and `specs/bed-simulator/spec.md` for the required behavior. `src/simulador_camas/` already loads `SimuladorConfig` (`SEMILLA`, `MODO_RAPIDO`, `CANTIDAD_BOXES`, `PROB_FALLO`, `LATENCIA_MAX_SEG`) and `python -m simulador_camas` binds `127.0.0.1:8001`. `create_app` registers no routes. `ConectorCamasHTTP` already posts `{"paciente_id", "clave"}` and reads `GET /estado`, and it accepts an injected `httpx` transport. `dominio/` is not involved.

Constraints:
- Do not edit `05_urgencia/sistema_camas_simulado.md` or the `ConectorCamas` port.
- Do not add SQLite tables. The simulator must not import `urgencia` or read its database.
- Tests must not sleep for real 3–6 second delays (`docs/backend-standards.md`).
- Sync handlers stay sync (architecture D13). External calls from `urgencia` stay outside SQLite transactions; this change does not alter that connector flow.

## Goals / Non-Goals

**Goals:**
- Hold pool position, `clave` assignments, control overrides, and the random sequence in one process-local service.
- Make a successful assignment visible to `GET /estado` before the response wait finishes, without holding the state lock during the wait.
- Let tests replace the sleeper and fix `SEMILLA` so every scenario in the delta spec runs in milliseconds.
- Drive one existing `ConectorCamasHTTP` call through the simulator app in-process.

**Non-Goals:**
- Changing retry, timeout, or `PENDIENTE_DE_BOX` behavior in `urgencia`.
- Persisting simulator state across restarts.
- Adding `GET /salud` to the simulator. `project-bootstrap` only requires `/docs` for this app.

## Decisions

1. **In-memory `ServicioCamas` in `src/simulador_camas/servicio.py`, created by `create_app`.**
   - *Rationale:* Assignments and control state are specified as process-local. A dedicated type can be constructed with a config, a sleeper, and a `random.Random` without FastAPI.
   - *Alternative considered:* SQLite inside the simulator. Rejected because a restart must clear assignments, and a second database would imply durability the contract does not give.

2. **One `threading.Lock` around state changes; sleep after releasing it.**
   - *Rationale:* Sync FastAPI handlers run on the thread pool, and the late-binding scenario needs `GET /estado` to observe a row while `POST /asignar` is still waiting. The lock covers lookup, pool advance, control counters, and random draws. `dormir(delay)` runs after the lock is released.
   - *Alternative considered:* Hold the lock during the wait. Rejected because `GET /estado` would block until the delayed response finished, hiding the late assignment.
   - New successful attempt under the lock: choose `BOX-{n}`, store `{clave, paciente_id, box}`, advance the pool, then sleep outside the lock. `n` starts at 1 and wraps to 1 after `CANTIDAD_BOXES`.
   - New failed attempt under the lock: do not store and do not advance the pool. Sleep outside the lock, then return HTTP 503.
   - Stored `clave`: return the stored pair immediately. Do not draw, do not consume control, and do not sleep. A different `paciente_id` still returns the stored pair.

3. **Control overrides replace random draws and do not call `random.Random`.**
   - *Rationale:* The spec requires forced failures and a cleared control to leave the seed at its next unused draw. Idempotent replays also skip the generator.
   - `fallos_consecutivos > 0` forces HTTP 503, decrements the counter, and does not bind a `clave`.
   - If `retardo_seg` is set, every new attempt (success or forced 503) waits that many seconds before the fast-mode divisor. If it is clear, a forced 503 waits 0 seconds and a random attempt draws `uniform(0, LATENCIA_MAX_SEG)`.
   - *Alternative considered:* Also drawing latency for forced 503s. Rejected because CA5-style tests would mix timeout with HTTP 503 and would consume the seed.

4. **Distinguish omitted control fields from JSON null.**
   - *Rationale:* Omitting `retardo_seg` must leave the override in place, while `null` must clear it. Pydantic defaults collapse those two cases.
   - The route reads a JSON object and applies a field only when its key is present. `fallos_consecutivos: null` or any value `< 0` returns HTTP 422 and leaves state unchanged. The same rule applies to a negative `retardo_seg`.
   - Success body: `{"fallos_consecutivos": <remaining>, "retardo_seg": <number or null>}`.
   - Invalid `POST /asignar` uses the same hand-built HTTP 422 `{"error": "solicitud_invalida"}`, not FastAPI's default `detail` list, so the body matches the spec.

5. **Inject `dormir: Callable[[float], None]`**, default `time.sleep`.
   - *Rationale:* The spec still requires the effective wait (including `/10` when `MODO_RAPIDO` is true). Tests pass a recorder and assert the number of seconds requested. Production and manual `curl` use `time.sleep`.
   - `create_app` keeps the current `config` argument and gains an optional sleeper so the existing `/docs` smoke test stays valid.

6. **Log from the simulator package only.**
   - Each `POST /asignar` logs one JSON object on logger `simulador_camas` with `componente`, `clave`, `paciente_id`, `resultado` (`ok`, `idempotente`, `http_503`, `solicitud_invalida`), `box` when present, and `latencia_ms` for the wait that was applied.
   - *Alternative considered:* Reuse `urgencia` logging helpers. Rejected because the simulator must not depend on the emergency service.

7. **Adapter proof uses `httpx.ASGITransport` and the existing `transport` argument on `ConectorCamasHTTP`.**
   - *Rationale:* The connector already classifies HTTP 200, HTTP 503, and `GET /estado`. One test with `PROB_FALLO=0`, `LATENCIA_MAX_SEG=0`, and a no-op sleeper shows a repeated `clave` yields one assignment through the real routes. No port or retry change.
   - The installed `httpx` ASGI transport is async-only. The test keeps `ConectorCamasHTTP` synchronous by wrapping `ASGITransport.handle_async_request` in a sync `httpx.BaseTransport`.

## Risks / Trade-offs

- **[A repeated `clave` with another `paciente_id` returns the stored id, which `ConectorCamasHTTP` classifies as `respuesta_invalida`]** → Mitigation: leave the connector unchanged. The simulator still stores one row. HU-05 decides how `urgencia` treats that classification.
- **[Random HTTP 503 also waits, so an unseeded manual call can take up to 6 seconds and still fail]** → Mitigation: that is the official contract. Tests set `SEMILLA`, `MODO_RAPIDO`, or `POST /control`, and replace `dormir`.
- **[Two concurrent new claves could share a label if the pool advanced outside the lock]** → Mitigation: pool advance and insert happen under the same lock, before sleep.
- **[Default FastAPI validation would return a different 422 body]** → Mitigation: validate the assign body in the route and return `solicitud_invalida` directly.

## Migration Plan

Restart `python -m simulador_camas`. Nothing is stored on disk, so the new process starts empty and rollback is the previous process. No SQLite migration and no change to `urgencia` startup.

## Open Questions

None. Forced-503 latency, null versus omitted control fields, and sleep-outside-the-lock are fixed above so the spec scenarios stay testable without changing their outcomes.
