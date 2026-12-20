# Proposal

## Why

`POST /asignaciones-box` can confirm whatever label the bed system returns when the episode has no stored box (`user-stories.md` HU-05-03, R5, CA5). The simulator only guarantees one box per `clave`. It rotates `BOX-1`..`BOX-{CANTIDAD_BOXES}` and never releases a label (architecture D10, `05_urgencia/sistema_camas_simulado.md`), so a later episode can be handed a label that is already `BOX_ASIGNADO`. HU-05-01 and HU-05-02 left that cross-episode occupancy, and the proof that clinical close does not free a label, to this story.

## What Changes

- When a successful bed response carries a label that another `asignacion_box` row already holds with `estado = BOX_ASIGNADO`, do not confirm it. Leave the claimant `EN_COLA` / `PENDIENTE_DE_BOX` with `box` null, `ultimo_error = box_ocupado`, and one `inconsistencia_camas` alert. Return HTTP 200 `pendiente_de_box`.
- Enforce that rule in SQLite with a partial unique index on `asignacion_box(box)` where `estado = 'BOX_ASIGNADO'` and `box` is not null, inside the existing close transaction (`BEGIN IMMEDIATE`). A constraint failure is `box_ocupado`, not HTTP 500.
- Keep the current `clave` `box:{paciente_id}:{triage_event_id}` on retry and on the collision. Do not mint a second key for the same episode.
- Keep the previous episode's `BOX_ASIGNADO` row when the patient is closed and later re-enters. A new episode uses the new triage event id. The old label stays occupied because the bed contract has no release.
- Two concurrent commands that receive the same label confirm at most one active holder.

The same-`clave` path that already stored a different label stays as it is: keep the stored box, confirm it, and emit `inconsistencia_camas` with `clave_dedup = inconsistencia_camas:{clave}:{box_devuelto}`.

### Out of Scope

- Graphical user interface, a real hospital bed system, and user authentication (`05_urgencia/`, `user-stories.md`).
- Calling the bed system from event intake, the CLI, `GET /cola`, `GET /alertas`, or temporal evaluation (D7, R6).
- Background recovery, late-response reconciliation, and `GET /estado` (`HU-05-04B`). Intake during a long bed outage (`HU-05-04A`).
- A release or free-box operation. Clinical `alta` / `hospitalizacion` does not delete or rewrite `asignacion_box`.
- Changing retry rules in `ejecutar_llamadas_asignacion_resiliente`, the simulator contract, `GET /metricas` (`HU-05-05`), or `GET /pacientes/{paciente_id}` (`HU-08-01`).

### Architectural Alignment Resolution

- **Open Point 2 (Box Assignment Trigger & Recovery)**: Unchanged. `POST /asignaciones-box` remains the only trigger. Recovery of a `clave` stuck on an occupied label stays open for `HU-05-04B`.
- **D10 (simulator occupancy)**: Resolved for local exclusivity. The simulator guarantee is one `clave` to one box, not one label to one episode. This change adds the local `BOX_ASIGNADO` constraint and does not treat pool wrap as a release.
- **Same-key label conflict**: Unchanged. It remains the HU-05-02 close, distinct from `box_ocupado`.

## Capabilities

### New Capabilities

- `active-box-exclusivity`: At most one `BOX_ASIGNADO` row per box label, the `box_ocupado` close, preservation of that occupancy across re-entry, and the documented limit of the simulator contract.

### Modified Capabilities

- `box-assignment-orchestration`: `Successful close stores one box` confirms a newly returned label only when no other row already holds it as `BOX_ASIGNADO`. An occupied label follows `active-box-exclusivity` instead of HTTP 201.

`resilient-bed-assignment` still does not close `estado_box` or emit alerts. `state-change-audit` already records a `tipo = box` row when `estado_box` changes. `alerts-query` already lists `inconsistencia_camas`. `sqlite-persistence` already applies numbered migrations and rejects duplicate `(paciente_id, episodio)` rows. `valid-event-processing` already resets the `paciente` snapshot on re-entry; this change does not alter that snapshot.

## Impact

- **Code:** `src/urgencia/aplicacion/asignar_box.py`; `src/urgencia/dominio/puertos.py`; `src/urgencia/infraestructura/persistencia/repositorio.py`; `tests/dobles.py`. Retry policy and `src/simulador_camas/` stay unchanged.
- **Data:** Migration `003_asignacion_box_box_activo.sql`. No new tables or columns.
- **API:** `POST /asignaciones-box` gains HTTP 200 `pendiente_de_box` with `ultimo_error = box_ocupado`. Occupant identity is only in `alerta.datos_json`, readable with the existing `GET /alertas?tipo=inconsistencia_camas`.
- **Docs:** `docs/api-spec.yml`, `docs/data-model.md`, `docs/development_guide.md`, `docs/backend-standards.md`.
- **Dependencies:** RT-02, RT-03, HU-07, HU-05-01, HU-05-02.
