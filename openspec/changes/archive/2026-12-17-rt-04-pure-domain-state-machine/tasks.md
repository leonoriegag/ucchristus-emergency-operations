# Tasks

## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [x] 0.1 Create feature branch `feature/rt-04-pure-domain-state-machine-backend` from current main branch and verify with `git branch --show-current`
- [x] 0.2 Verify clean working tree and Python 3.12 test environment (`pytest --version`, `ruff --version`)

## 1. Domain Models & State Machine (TDD)

- [x] 1.1 Write failing unit tests in `tests/unitarios/test_estados_dominio.py` covering all valid transitions (`None -> REGISTRADO -> EN_COLA -> EN_ATENCION -> CERRADO`, `EN_COLA -> CERRADO`), patient re-entry (`CERRADO + llegada -> REGISTRADO` with `episodio + 1`), and all rejection codes (`paciente_desconocido`, `transicion_invalida`, `llegada_repetida`, `tiempo_no_monotonico`, `payload_invalido`)
- [x] 1.2 Implement pure domain enums and immutable dataclasses in `src/urgencia/dominio/modelos.py` (`EstadoEpisodio`, `EstadoBox`, `TipoEvento`, `MotivoRechazo`, `EpisodioPaciente`, `EventoDominio`, `CambioEstadoDominio`, `ResultadoTransicion`, `TiemposObjetivo`, `EntradaCola`, `AlertaDominio`, `ResultadoEvaluacionTemporal`) and verify imports succeed
- [x] 1.3 Implement deterministic state machine `aplicar_evento` in `src/urgencia/dominio/estados.py` and verify all tests in `tests/unitarios/test_estados_dominio.py` pass

## 2. Clinical Rules & Temporal Evaluation (TDD)

- [x] 2.1 Write failing unit tests in `tests/unitarios/test_reglas_y_evaluacion.py` covering `R2` wait targets, `R3` queue sorting and `paciente_id` tie-breaking, `R4` single-step escalation (`== 2x` vs `> 2x`, `C1`/`C2` non-escalation, exact CA2 reason template), `R5` box idempotency key, `R7` effective-C3 saturation (`count == 4` vs `5`, `59` min vs `60` min rolling cooldown), and CA1/CA2 (`PAC-101`..`PAC-104` at `2026-12-16T11:05`)
- [x] 2.2 Implement `src/urgencia/dominio/reglas.py` (`clave_asignacion_box`, `calcular_espera_min`, `calcular_categoria_efectiva`, `formatear_motivo_escalamiento`, `ordenar_cola`, `contar_c3_efectivos`) and verify rule unit tests pass
- [x] 2.3 Implement pure reference-time evaluation `evaluar_estado_temporal` in `src/urgencia/dominio/evaluacion.py` and verify all tests in `tests/unitarios/test_reglas_y_evaluacion.py` pass

## 3. Domain Exports & Purity Verification

- [x] 3.1 Export public domain symbols in `src/urgencia/dominio/__init__.py` and verify via unit test that `src/urgencia/dominio/` has zero imports from `fastapi`, `sqlite3`, `httpx`, or wall-clock `datetime.now()`

## 4. Review and Update Existing Unit Tests (MANDATORY)

- [x] 4.1 Review existing tests under `tests/unitarios/` and `tests/integracion/` to ensure no regressions or conflicting domain expectations; update or extend if needed and verify with `pytest tests/unitarios/`

## 5. Run Unit Tests and Verify Database State (MANDATORY - AGENT MUST EXECUTE)

- [x] 5.1 Capture pre-test SQLite baseline (confirming no unintended persistent DB files or schema drift in `PRAGMA user_version`)
- [x] 5.2 Run targeted unit tests `pytest tests/unitarios/test_estados_dominio.py tests/unitarios/test_reglas_y_evaluacion.py --cov=urgencia.dominio` and confirm `>= 90%` coverage
- [x] 5.3 Run full `pytest` suite and `ruff check .`
- [x] 5.4 Verify post-test SQLite state and clean up any temporary test artifacts
- [x] 5.5 Create verification report `openspec/changes/rt-04-pure-domain-state-machine/specs/pure-domain-state-machine/reports/YYYY-MM-DD-step-5-unit-test-and-db-verification.md`
- [x] 5.6 Mark Step 5 complete only after all tests pass, linter is clean, and report exists

## 6. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)

- [x] 6.1 Start `urgencia` on port `8000` with a temporary SQLite DB and verify `/salud` responds `200 OK` via `curl` (noting `RT-04` adds no new HTTP endpoints; full `/eventos` and `/cola` curl testing belongs to `HU-01`/`HU-02`)
- [x] 6.2 Document executed `curl` command, response, and temporary DB cleanup

## 7. E2E Testing (MANDATORY - AGENT MUST EXECUTE)

- [x] 7.1 Run `pytest tests/extremo_a_extremo/` (no GUI in scope) and document test outcomes

## 8. Update Technical Documentation (MANDATORY)

- [x] 8.1 Verify `docs/data-model.md`, `docs/backend-standards.md`, and `docs/development_guide.md` remain synchronized with `src/urgencia/dominio/` module names and state-machine behavior; update if any discrepancy is found

## Workflow follow-up

- Run `openspec validate rt-04-pure-domain-state-machine` after planning and before archiving.
- Archive the change with `/openspec-archive-change` once all implementation and verification tasks are complete.
