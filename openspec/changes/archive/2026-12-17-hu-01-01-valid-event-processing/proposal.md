# Proposal: Transactional Valid Event Processing and Episode Updates (`HU-01-01`)

## Why

`HU-01-02` and `HU-01-03` established syntactic/semantic event validation, rejection codes, and append-only reception auditing, while `HU-08-02A` established `cambio_estado` auditing. However, `HU-01-01` ("Procesar eventos válidos y actualizar episodios") still needs an explicit capability contract, end-to-end verification, and targeted tests covering atomic episode updates, transaction rollback guarantees, patient re-entry field resets, and boundary timestamp semantics (`fecha_hora == ultimo_evento_en`, monotonic `reloj_de_dominio`, and separation from operational time).

## What Changes

- Formalize the end-to-end transactional processing behavior for valid emergency events (`llegada`, `triage`, `inicio_atencion`, `alta`, `hospitalizacion`) across `POST /eventos`, `POST /eventos/lote`, `procesar_evento`, and `RepositorioSQLite`.
- Guarantee atomic commit and rollback across `paciente`, `cambio_estado`, `sistema.reloj_de_dominio`, and `evento_recibido` (`aceptado`) inside a single SQLite `BEGIN IMMEDIATE` transaction.
- Specify and verify patient re-entry semantics after `CERRADO` (`episodio + 1` and reset of all prior episode fields including `categoria`, `triage_en`, `triage_event_id`, `atencion_en`, `box_evento`, `cierre_en`, `tipo_cierre`, `escalada_a`, `box`, and `estado_box = 'SIN_ASIGNAR'`).
- Specify and verify event-time vs. operational-time boundaries (`fecha_hora == paciente.ultimo_evento_en` allowed; `reloj_de_dominio` advances monotonically to `max(reloj_de_dominio, fecha_hora)`; `recibido_en` uses `Reloj.ahora()`).
- Add comprehensive unit and integration tests for valid processing, mid-transaction rollback, re-entry, and boundary timestamps.

### Scope Boundaries & Architectural Alignment

- **Out of Scope**: Graphical User Interface (GUI), real hospital bed system integration, and user authentication (per `user-stories.md` and `05_urgencia/`).
- **Architectural Alignment (`docs/backend-standards.md`)**:
  - *Time-Source Matrix (`RT-06`)*: Episode state transitions, `paciente.ultimo_evento_en`, and `sistema.reloj_de_dominio` use event time (`fecha_hora`); operational metadata (`evento_recibido.recibido_en`) uses `Reloj.ahora()`.
  - *Informational `inicio_atencion.box` (`D5`)*: Stored in `paciente.box_evento` without cross-checking the bed simulator.
  - *Single Transaction per Event (`D2`)*: Domain state, `cambio_estado`, `reloj_de_dominio`, and `aceptado` reception audit commit atomically.

## Capabilities

### New Capabilities
- `valid-event-processing`: Transactional processing of valid emergency events, atomic episode updates, mid-transaction rollback safety, patient re-entry resets, and event-time vs. operational-time boundary semantics.

### Modified Capabilities
<!-- No existing capability requirements are changing; pure-domain-state-machine, event-validation-and-rejection, received-event-audit, and state-change-audit remain intact. -->

## Impact

- **Domain & Application**: `src/urgencia/dominio/estados.py`, `src/urgencia/aplicacion/procesar_evento.py`
- **Persistence**: `src/urgencia/infraestructura/persistencia/repositorio.py`
- **API**: `src/urgencia/api/rutas/eventos.py` (`POST /eventos`, `POST /eventos/lote`)
- **Tests**: `tests/unitarios/`, `tests/integracion/`, `tests/extremo_a_extremo/`
- **Docs**: `docs/data-model.md`, `docs/api-spec.yml`, `docs/backend-standards.md` (verified for alignment)
