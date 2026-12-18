# Design

## Context

See `proposal.md` for motivation and scope. Currently, `evento_recibido` is defined in `src/urgencia/infraestructura/persistencia/migraciones/001_inicial.sql`, `dominio/estados.py` implements `evaluar_transicion`, and `dominio/puertos.py` defines `Repositorio` and `Reloj`. However, there is no application use case or API route ingesting events into `evento_recibido`, and `uq_evento_recibido_event_id_no_dup` only excludes `resultado != 'duplicado'`, which would block appending `duplicado_inconsistente` rejections for a repeated `event_id`.

## Goals / Non-Goals

**Goals:**
- Keep `src/urgencia/dominio/` pure (zero imports from FastAPI, `sqlite3`, `httpx`, or wall-clock `datetime.now()`).
- Isolate reception auditing from domain state mutation with explicit transaction boundaries so domain rejections and mid-transaction failures never erase `evento_recibido` records.
- Resolve Architectural Alignment Point #3 (`docs/backend-standards.md`) by auditing malformed JSON and identifier-missing payloads before returning HTTP `400`.
- Support concurrent `event_id` submissions safely via `sqlite3.IntegrityError` catch-and-requery.

**Non-Goals:**
- Implementing `GET /eventos` or a dedicated `evento_recibido` query endpoint (not in `docs/api-spec.yml` or `HU-01-03`).
- Implementing full `HU-01-01`/`HU-01-02` alert generation or box assignment triggers beyond persisting accepted/rejected episode transitions needed to prove `HU-01-03` transaction boundaries.
- Changing `simulador_camas` or adding GUI/authentication.

## Decisions

1. **Two-Boundary Transaction Flow in Application Layer (`aplicacion/procesar_evento.py`):**
   - **Pre-check / Deduplication:** Read `obtener_evento_original(event_id)` to detect `duplicado` vs `duplicado_inconsistente` before mutating domain state. If repeated, append the new `evento_recibido` row in its own transaction and return immediately.
   - **Accepted Path:** Inside a single `repo.ejecutar_en_transaccion(...)` (`BEGIN IMMEDIATE`), apply domain transition, save `paciente`, `cambio_estado`, `reloj_de_dominio`, and insert `evento_recibido` (`resultado = 'aceptado'`, `episodio` set).
   - **Rejected / Failed Path:** If domain validation rejects, no domain writes occur and `evento_recibido` (`resultado = 'rechazado'`) is committed in a dedicated transaction. If an unexpected exception occurs inside the domain transaction, `transaccion_escritura` rolls back all domain writes, and a separate compensating transaction persists `evento_recibido` (`resultado = 'rechazado'`, `motivo_codigo = 'error_procesamiento'`).
   - *Alternative considered:* Inserting `evento_recibido` with `resultado = 'pendiente'` first and updating it later. Rejected because `HU-01-03` requires `evento_recibido` to be append-only (no `UPDATE` on audit rows).

2. **Canonical Payload Hashing:**
   - For valid JSON dicts, compute SHA-256 over `json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`.
   - For unparseable bytes/text, compute SHA-256 over the raw UTF-8 (with `errors="replace"` for invalid bytes) body and store the raw text in `payload_json`.

3. **Unparseable / Missing-Identifier Payloads (`INVALID:<uuid4>`):**
   - Because `evento_recibido.event_id` is `NOT NULL`, payloads that are unparseable JSON or lack `event_id` receive a synthetic `INVALID:<uuid4>` identifier so they are persisted append-only without colliding or altering column nullability.
   - `POST /eventos` reads raw request bytes via `request.body()` rather than relying solely on FastAPI/Pydantic automatic `422` body parsing, ensuring malformed JSON (`400`) and missing `event_id`/`paciente_id` (`400`) are both audited before returning `ErrorResponse`.

4. **Migration `002_evento_recibido_inconsistente.sql`:**
   - Recreate `uq_evento_recibido_event_id_no_dup` as:
     ```sql
     DROP INDEX IF EXISTS uq_evento_recibido_event_id_no_dup;
     CREATE UNIQUE INDEX uq_evento_recibido_event_id_no_dup
         ON evento_recibido(event_id)
         WHERE resultado = 'aceptado'
            OR (resultado = 'rechazado' AND COALESCE(motivo_codigo, '') != 'duplicado_inconsistente');
     ```
   - Preserves DB-level single-processing guarantee for `event_id` while allowing append-only rows for both `duplicado` and `duplicado_inconsistente`.

5. **Concurrency Race Handling:**
   - If two concurrent requests with the same `event_id` pass the initial read simultaneously, the second commit hits `sqlite3.IntegrityError` on `uq_evento_recibido_event_id_no_dup`. `RepositorioSQLite` / the use case catches `IntegrityError`, re-queries `obtener_evento_original(event_id)`, and appends `duplicado` or `duplicado_inconsistente`.

## Risks / Trade-offs

- **[Risk] Compensating audit write on `error_procesamiento` could fail if SQLite disk is full or locked beyond 5 s** → Mitigation: Log the failure via `infraestructura/registro.py` with full correlation fields (`event_id`, `paciente_id`, `resultado`) so operational logs still retain the trace.
- **[Risk] `INVALID:<uuid4>` synthetic IDs in `evento_recibido`** → Mitigation: Prefix `INVALID:` makes synthetic IDs unmistakable in audits and avoids `NULL` handling complexity in `event_id` indexes.
