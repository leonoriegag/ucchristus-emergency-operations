# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/hu-07-bed-simulator-backend` from the current default branch and verify `git branch --show-current` outputs `feature/hu-07-bed-simulator-backend`.

## 1. In-memory assignment service (TDD)

- [x] 1.1 Add failing tests in `tests/simulador/test_servicio_camas.py` for a first successful `clave` returning `BOX-1`, a repeated `clave` (including a different `paciente_id`) keeping one stored row, a failed attempt leaving the pool on `BOX-1`, and the same `SEMILLA` reproducing failure, latency, and box order. Verify `pytest tests/simulador/test_servicio_camas.py` fails before implementation.
- [x] 1.2 Implement `ServicioCamas` in `src/simulador_camas/servicio.py` with an injected sleeper, a `threading.Lock`, and `random.Random(SEMILLA)` when a seed is set. Verify the tests from 1.1 pass.
- [x] 1.3 Extend `tests/simulador/test_servicio_camas.py` for `MODO_RAPIDO` dividing waits by 10, `POST /control` semantics (forced 503s do not bind or consume the seed, `retardo_seg` null clears only when present, omitted fields stay unchanged, a stored `clave` ignores control), store-before-sleep late binding, pool wrap without dropping rows, and two concurrent calls for one new `clave` creating one row. Verify these tests fail, then make `ServicioCamas` pass them without calling the real `time.sleep`.

## 2. HTTP contract (TDD)

- [x] 2.1 Add failing `TestClient` tests in `tests/simulador/test_contrato_http.py` for `POST /asignar` HTTP 200, HTTP 422 `{"error": "solicitud_invalida"}` when `clave` is missing, `GET /estado` empty and then ordered, and `POST /control` echo, null-versus-omitted delay, and HTTP 422 on a negative value. Verify `pytest tests/simulador/test_contrato_http.py` fails before the routes exist.
- [x] 2.2 Register `POST /asignar`, `GET /estado`, and `POST /control` in `src/simulador_camas/app.py`, validate bodies in the route so invalid assign requests return `solicitud_invalida` rather than FastAPI's `detail` list, and emit one `simulador_camas` JSON log per assign. Verify `pytest tests/simulador/test_contrato_http.py tests/integracion/test_smoke_arranque.py -k simulador` passes and `/docs` still returns HTTP 200.
- [x] 2.3 Keep `src/simulador_camas/__main__.py` bound to `127.0.0.1:8001`. Verify a test or direct inspection shows that host and port, and that assignment tests never open the `urgencia` SQLite file.

## 3. Adapter contract against the simulator

- [x] 3.1 Add a failing test in `tests/conector/test_conector_camas.py` that points `ConectorCamasHTTP` at `create_app` through `httpx.ASGITransport` with `PROB_FALLO=0`, zero latency, and a no-op sleeper. Verify two `asignar_box` calls with the same `clave` and one `consultar_estado` call produce a single assignment, then make that test pass without changing `ConectorCamas` or adding retries.

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review `tests/integracion/test_smoke_arranque.py` and `tests/conector/test_conector_camas.py` for compatibility with the extended `create_app` signature. Verify `pytest tests/integracion/test_smoke_arranque.py tests/conector/test_conector_camas.py` passes.

## 5. Run Unit Tests and Verify Database State (MANDATORY)

- [x] 5.1 Capture a pre-test SQLite baseline when `data/urgencia.db` exists (`PRAGMA user_version` and row counts for `asignacion_box` and `intento_asignacion`). Record that the simulator has no database of its own.
- [x] 5.2 Run `pytest tests/simulador/ tests/conector/test_conector_camas.py tests/integracion/test_smoke_arranque.py` and verify all pass.
- [x] 5.3 Run `pytest` and `ruff check .` and verify zero failures and zero lint errors.
- [x] 5.4 Re-check the SQLite baseline from 5.1 and restore it if any value changed.
- [x] 5.5 Create `openspec/changes/hu-07-bed-simulator/specs/hu-07-bed-simulator/reports/YYYY-MM-DD-step-5-unit-test-and-db-verification.md` with the commands, results, and database comparison.
- [x] 5.6 Mark this step complete only after the tests pass, the database matches the baseline, and the report file exists.

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `python -m simulador_camas` on `127.0.0.1:8001` with `SEMILLA` and `MODO_RAPIDO=true`, and start `urgencia` on a temporary SQLite file so existing startup behavior is still available. The agent must execute this; do not hand it to the user.
- [x] 6.2 With `curl`, verify `POST /asignar` success, a repeated `clave` returning the same `box`, `GET /estado` listing that clave once, `POST /control` forced HTTP 503 without a new row, HTTP 422 for a missing `clave`, and a forced delay that is divided by 10. Do not sleep for a real 6 second wait.
- [x] 6.3 Record the `curl` commands and responses in the step 5 report, stop both processes, and delete the temporary `urgencia` database.

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Run `pytest tests/extremo_a_extremo/` and verify the existing CA1–CA6, dataset, and out-of-order tests pass. The agent must execute this; do not hand it to the user. GUI/Playwright does not apply.

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Update `docs/api-spec.yml` for HTTP 422 `{"error": "solicitud_invalida"}`, `POST /control` echo body, omitted versus null `retardo_seg`, pool wrap, and the absence of a release or exhaustion error.
- [x] 8.2 Update `docs/development_guide.md` so `CANTIDAD_BOXES`, fast mode, and `POST /control` match the implemented behavior, and verify `docs/backend-standards.md` still matches D10. Leave `docs/data-model.md` unchanged and confirm it gained no simulator tables.
