---
description: This document contains all development rules and guidelines for this project, applicable to all AI agents (Claude, Cursor, Codex, Gemini, etc.).
alwaysApply: true
---

# Base Development Standards

## 1. Core Principles

- **Small tasks, one at a time**: Always work in baby steps, one at a time. Never go forward more than one step.
- **Test-Driven Development (TDD)**: Start with failing tests for any new functionality, according to the task details.
- **Type Safety**: All Python code must be fully typed using type annotations (`typing` / Python 3.12 built-in generics) and validated with Pydantic at boundaries.
- **Clear Naming**: Use clear, descriptive names for all variables, functions, classes, and modules.
- **Incremental Changes**: Prefer incremental, focused changes over large, complex modifications.
- **Question Assumptions**: Always question assumptions and inferences. Distinguish explicit challenge requirements (`[REQUISITO]`) from design decisions (`[DECISIÓN]`), assumptions (`[SUPUESTO]`), and open points (`[PENDIENTE]`).
- **Pattern Detection**: Detect and highlight repeated code patterns (DRY).
- **Deterministic Domain Logic**: Clinical triage prioritization, wait-time escalation, and saturation detection MUST be 100% deterministic and derived from explicit rules—never delegated to an LLM or wall-clock side effects.

## 2. Language Standards

- **English Only for Technical Artifacts**: All technical documentation, planning artifacts, commit messages, and general code comments/docstrings must be written in English.
- **Contract-Bound Domain Identifiers**: Preserve exact field names, event types, rejection codes, and acceptance message templates required by the challenge datasets and contracts (`05_urgencia/eventos.jsonl`, `05_urgencia/ejemplos_aceptacion.json`, `05_urgencia/tiempos_objetivo.json`, `05_urgencia/sistema_camas_simulado.md`)—for example: `paciente_id`, `event_id`, `fecha_hora`, `categoria`, `categoria_efectiva`, `escalada`, `motivo`, `llegada`, `triage`, `inicio_atencion`, `alta`, `hospitalizacion`, and `"escalada de C{origen} a C{destino}: espera {espera} min > 2 x {objetivo} min"`.
- **Internal Code & Schema Naming**: Follow the project's established Spanish domain identifiers in `architecture.md` where already defined for database tables and modules (`urgencia`, `simulador_camas`), or English for new generic technical helpers, keeping naming consistent within each module.

## 3. Specific Standards

For detailed standards and guidelines specific to different areas of the project, refer to:

- [Backend Standards](./backend-standards.md) — Python 3.12 / FastAPI / SQLite architecture, domain rules, resilience patterns, security, and testing best practices
- [Frontend Standards](./frontend-standards.md) — Frontend conventions (note: GUI is out of scope for this challenge; kept for framework completeness)
- [Documentation Standards](./documentation-standards.md) — Technical documentation structure, formatting, and maintenance guidelines
- [OpenSpec Tasks Mandatory Steps](./openspec-tasks-mandatory-steps.md) — Required checklist and execution rules when creating or updating OpenSpec `tasks.md` files
- [Data Model](./data-model.md) — SQLite schema, episode lifecycle, box states, and entity relationships
- [API Specification](./api-spec.yml) — OpenAPI 3.0 contract for the Emergency Triage Service and Simulated Bed System
- [Development Guide](./development_guide.md) — Environment setup, configuration, CLI usage, and test execution

## 4. Project Skills

- Skills live in `ai-specs/skills`.
- When a request matches a skill, load and follow the corresponding `SKILL.md` automatically before continuing.
- Also load any referenced files in the skill folder (for example, `references/*.md`) when the skill requires them.

## 5. Planning Model Requirement

Planning workflows must run with Opus high reasoning (when using Claude models).

This requirement applies to:
- `enrich-us`
- `openspec-ff-change`
- `openspec-continue-change`

Before starting any of these workflows, verify the session is using Opus high reasoning. If it is not, **self-correct** by adding `"model": "claude-opus-4-7"` to `.claude/settings.json` (use the `update-config` skill or edit directly), then continue — do not stop and ask the user. Do the same to come back to sonnet medium for any other step.

## 6. Symlink Integrity and Multi-Agent Portability

- **Canonical Source**: Keep reusable artifacts in `ai-specs` as the canonical source. Agent-specific paths (such as `.claude` and `.cursor`) should reference them through symlinks when possible.
- **Update Safety**: Whenever a file is renamed, moved, or its suffix changes, verify and update all symlinks that target it before considering the change complete.
- **New Artifact Linking**: Whenever creating a new artifact that requires multi-agent exposure (for example new agents or skills in `ai-specs`), create the corresponding symlinks from the expected agent-specific reference paths.
- **External Customization Review**: Whenever customization is introduced outside `ai-specs`, evaluate whether it should be moved into `ai-specs` and replaced with symlinks from the original locations.
- **Completion Gate**: A change is incomplete if it leaves broken symlinks, stale targets, or duplicated canonical artifacts across agent-specific folders.

## 7. Mandatory OpenSpec Artifact Updates for Post-Apply Changes

When a new fix/change request appears after `opsx:apply` (or `/apply`) and before `opsx:archive` (or `/archive`), agents must treat it as a spec update first, not as an informal "fix this quickly". Documentation is the single source of truth.

Required order:

1. Update the current OpenSpec change artifacts that are affected (for example: scenarios, requirements/specs, and `tasks.md`). Do not add tasks as "bugfixes" but as part of the initial design in the proper section.
2. If artifact regeneration is needed, run the corresponding OpenSpec step (`opsx:continue`, `opsx:ff`, or equivalent) before coding.
3. Implement code only after artifacts reflect the new request.
4. Re-run verification against the updated artifacts before archiving.

Do not apply direct code-only fixes in this window without updating OpenSpec artifacts.
