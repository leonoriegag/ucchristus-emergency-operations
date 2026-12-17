---
description: Enforce mandatory steps from openspec/config.yaml when creating tasks.md artifacts and ensure agent executes all manual and automated verification steps.
alwaysApply: true
---

# OpenSpec Tasks: Mandatory Steps Enforcement

When creating or updating `tasks.md` artifacts in OpenSpec changes, you MUST:

## 1. Read `openspec/config.yaml` First

**BEFORE** creating or updating any `tasks.md` file, read `openspec/config.yaml` to understand:
- Project constraints and rules
- Branch naming conventions
- Task structure requirements
- Testing and documentation requirements

## 2. Mandatory Steps

All implementation tasks MUST include these steps in the correct order:

### Step 0: Create Feature Branch (MUST BE FIRST)
- **Location**: Must be the very first step (Step 0)
- **Branch naming**: `feature/<ticket-id>` or `feature/<change-name>-backend`
- **Action**: Create and switch to the feature branch before any code changes

### Mandatory Steps (Must Be Included):
- **Step N**: Review and Update Existing Unit Tests (MANDATORY)
- **Step N+1**: Run Unit Tests (`pytest`) and Verify SQLite Database State (MANDATORY)
- **Step N+2**: Manual Endpoint Testing with `curl` (MANDATORY for API changes) — **AGENT MUST EXECUTE**
- **Step N+3**: E2E Testing with Playwright MCP (applicable ONLY if a frontend/GUI is added; otherwise run backend/simulator E2E suite via `pytest tests/extremo_a_extremo/`) — **AGENT MUST EXECUTE**
- **Step N+4**: Update Technical Documentation (`docs/data-model.md`, `docs/api-spec.yml`, `docs/backend-standards.md`, `docs/development_guide.md`) (MANDATORY)

## 3. Manual Testing Requirements — CRITICAL: Agent Must Execute

**IMPORTANT**: The coding agent (AI) MUST perform all testing steps itself. **NEVER delegate testing to the user**. These tests must be executed by the agent to mark tasks as completed in `tasks.md`.

### Step N+1: Run Unit Tests and Verify Database State (MANDATORY)

1. **Prepare Test Environment**:
   - Ensure Python 3.12 environment and dependencies (`pytest`, `ruff`) are available.
   - Capture pre-test SQLite database state relevant to the change (table counts, `PRAGMA user_version`, key records) if testing against a persistent DB file.
   - Document the exact test command(s) that will be executed.

2. **Run Targeted Unit Tests First**:
   - Execute focused `pytest` tests for the modified module(s) and related behavior.
   - Confirm failures are resolved and no regressions appear in targeted scope.

3. **Run Broader Test Suite & Linter**:
   - Execute `pytest` and `ruff check .`.
   - Record total test counts, failures, runtime, and coverage.

4. **Verify Post-Test Database State**:
   - Re-check the same SQLite indicators captured before tests.
   - Confirm no unintended mutations remain after tests complete; restore state if needed.

5. **Create Unit Test Verification Report in Spec Folder**:
   - Save report under the current change folder in `specs/<change-name>/reports/`.
   - Filename pattern: `YYYY-MM-DD-step-N+1-unit-test-and-db-verification.md`.
   - Include executed commands, summarized results, database pre/post comparison, and cleanup actions.

6. **Mark Task as Completed**: Only after tests pass, database state is verified/restored, and the report file is created.

**Report Template** (store in `specs/<change-name>/reports/`):
```markdown
# Step N+1 Report - Unit Tests and Database Verification

- Date: YYYY-MM-DD
- Change: <change-name>
- Agent: <agent-name>

## Commands Executed
- `<command 1>`
- `<command 2>`

## Unit Test Results
- Targeted tests: X passed, Y failed, Z skipped
- Full/required suite: X passed, Y failed, Z skipped
- Runtime: <duration>
- Notes: <flaky tests, retries, exceptions>

## Database State Verification
- Pre-test baseline:
  - <metric/table/check>: <value>
- Post-test validation:
  - <metric/table/check>: <value>
- State restored: Yes/No
- Restoration actions (if any): <actions>

## Outcome
- Step N+1 status: PASS/FAIL
- Blocking issues: <none or list>
```

### Step N+2: Manual Endpoint Testing with `curl` (MANDATORY)

1. **Prepare Test Environment**: Start `urgencia` (`uvicorn` on port `8000`) and `simulador_camas` (port `8001` if testing box assignment) against a temporary/test SQLite database.
2. **Test Endpoints**: Execute `curl` commands for all added/modified `GET` and `POST` endpoints, verifying HTTP status codes (`200`, `201`, `400`, `404`, `409`, `422`) and JSON payloads against `docs/api-spec.yml`.
3. **Test Error & Idempotency Cases**: Verify duplicate `event_id`, out-of-order rejection, and bed-system timeout/retry behavior.
4. **Restore Database State**: Clean up or reset the test SQLite database after verification.
5. **Document**: Record executed `curl` commands, responses, and cleanup in the change report before marking complete.

### Step N+3: E2E Testing (MANDATORY)

- **Without GUI (current scope)**: Run the automated backend + simulator E2E suite (`pytest tests/extremo_a_extremo/`) covering `CA1`–`CA6`, full dataset verification (`05_urgencia/ejemplos_aceptacion.json`), and out-of-order events.
- **If a GUI is introduced**: Execute Playwright MCP browser tests (`browser_navigate`, `browser_click`, `browser_snapshot`) against running frontend and backend servers, then restore database state.

## 4. Verification Checklist

Before finalizing any `tasks.md` file, verify:
- [ ] Step 0 (Create Feature Branch) is the FIRST step
- [ ] All mandatory steps from `openspec/config.yaml` are included
- [ ] Steps are numbered sequentially
- [ ] Mandatory steps are clearly marked with `(MANDATORY)` label
- [ ] Branch naming follows `feature/<name>-backend`
- [ ] Step N+1 includes report path and naming convention in `specs/<change-name>/reports/`
- [ ] Manual testing steps explicitly state `AGENT MUST EXECUTE`
- [ ] Tasks include SQLite database state restoration steps
- [ ] E2E testing step references `pytest tests/extremo_a_extremo/` (or Playwright MCP if GUI is added)

## 5. Example Structure

```markdown
## 0. Setup: Create Feature Branch (MANDATORY - FIRST STEP)

- [ ] 0.1 Create feature branch `feature/<change-name>-backend` from main branch
- [ ] 0.2 Verify branch creation and current branch status

## 1. Domain & Application Tests (TDD)
...

## N. Review and Update Existing Unit Tests (MANDATORY)
...

## N+1. Run Unit Tests and Verify Database State (MANDATORY)
- [ ] N+1.1 Capture pre-test SQLite baseline for impacted tables
- [ ] N+1.2 Run targeted pytest suite for changed modules
- [ ] N+1.3 Run full pytest suite and `ruff check .`
- [ ] N+1.4 Verify post-test SQLite state and restore if needed
- [ ] N+1.5 Create report `specs/<change-name>/reports/YYYY-MM-DD-step-N+1-unit-test-and-db-verification.md`
- [ ] N+1.6 Mark step complete only after tests pass and report exists

## N+2. Manual Endpoint Testing with curl (MANDATORY - AGENT MUST EXECUTE)
- [ ] N+2.1 Start service (and simulator if needed) with test SQLite DB
- [ ] N+2.2 Test affected GET/POST endpoints and error cases with curl
- [ ] N+2.3 Document curl commands and responses
- [ ] N+2.4 Restore/clean test database state

## N+3. E2E Testing (MANDATORY - AGENT MUST EXECUTE)
- [ ] N+3.1 Run `pytest tests/extremo_a_extremo/` (Playwright MCP only if GUI exists)
- [ ] N+3.2 Document test outcomes

## N+4. Update Technical Documentation (MANDATORY)
- [ ] N+4.1 Update `docs/data-model.md`, `docs/api-spec.yml`, `docs/backend-standards.md`, or `docs/development_guide.md` as applicable
```
