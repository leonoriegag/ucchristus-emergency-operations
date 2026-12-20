# Design

## Context

See `proposal.md` for motivation and scope. `HU-01-03` already established `evento_recibido` append-only auditing, canonical SHA-256 hashing (`_hash_canonico`), the partial unique index `uq_evento_recibido_event_id_no_dup` (`002_evento_recibido_inconsistente.sql`), and `ConflictoIntegridadError` handling in `src/urgencia/aplicacion/procesar_evento.py`. `HU-06` closes `CA3` by verifying and hardening these mechanisms against key-reordered equivalent payloads, strict side-effect isolation, and real multi-threaded SQLite concurrency.

## Goals / Non-Goals

**Goals:**
- Guarantee deterministic classification of repeated `event_id` payloads into `duplicado` (HTTP `200`) vs `duplicado_inconsistente` (HTTP `422`) using canonical JSON hashing.
- Guarantee zero domain side effects (`paciente`, `cambio_estado`, `alerta`, `asignacion_box`, `sistema.reloj_de_dominio`) on any `duplicado` or `duplicado_inconsistente` reception.
- Verify real SQLite concurrent `event_id` race resolution through `uq_evento_recibido_event_id_no_dup` and `ConflictoIntegridadError` re-querying.

**Non-Goals:**
- Changing the `evento_recibido` schema or adding new HTTP endpoints (existing `POST /eventos` and `POST /eventos/lote` contracts in `docs/api-spec.yml` already cover `CA3`).
- Implementing GUI, real bed-system integration, or authentication.

## Decisions

1. **Canonical JSON Hashing over Raw Byte Hashing**
   - **Decision**: Hash `json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` for parsed JSON objects.
   - **Rationale**: Retransmissions across serializers or HTTP clients may reorder JSON keys or change whitespace without changing semantic content. Raw byte hashing would falsely reject equivalent retransmissions as `duplicado_inconsistente`.
   - **Alternative**: Raw byte SHA-256 (retained only for unparseable payloads before JSON parsing).

2. **Partial Unique Index + `ConflictoIntegridadError` Re-Query Pattern**
   - **Decision**: Enforce uniqueness at the DB layer via `uq_evento_recibido_event_id_no_dup` on `evento_recibido(event_id)` (covering `aceptado` and non-inconsistent `rechazado` rows), and catch `ConflictoIntegridadError` in `_procesar_objeto` to re-query `obtener_evento_original(event_id)` and delegate to `_resolver_repetido`.
   - **Rationale**: Application-only pre-checks (`obtener_evento_original`) have a TOCTOU window under concurrent requests. Relying on SQLite's unique index inside `BEGIN IMMEDIATE` transactions guarantees at-most-once domain execution while still allowing append-only `duplicado` / `duplicado_inconsistente` audit rows.

3. **Real Multi-Threaded SQLite Verification**
   - **Decision**: Add integration tests executing concurrent threads against a shared file-backed SQLite database (WAL mode, `busy_timeout=5000`) via `TestClient` / `procesar_evento_dict` in addition to existing mock-based race tests.
   - **Rationale**: Mocked `IntegrityError` tests verify application control flow, while real concurrent SQLite tests verify `PRAGMA busy_timeout`, `BEGIN IMMEDIATE` serialization, and `uq_evento_recibido_event_id_no_dup` end-to-end.

## Risks / Trade-offs

- **SQLite Lock Contention Under High Concurrency** → Mitigated by `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, and keeping write transactions short (`BEGIN IMMEDIATE` only around DB reads/writes, with zero external I/O inside transactions).
- **Minimal Code Diff** → Because `HU-01-03` already implemented the core deduplication path, `HU-06` primarily adds missing edge-case/concurrency tests and any targeted fixes uncovered during TDD.
