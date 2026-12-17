---
description: Standards and best practices for technical documentation in this project, including documentation structure, update processes, and language rules.
globs:
alwaysApply: true
---
# Rules and Patterns for Documentation and AI Specs

## Introduction
Technical documentation applies to all documentation relative to the project, such as the data model (`data-model.md`), README, API specs (`api-spec.yml`), development guide (`development_guide.md`), and standards docs (`*-standards.md`) that describe how the project is structured, runs, and operates.
AI specs refer to the documents that explain to AI agents how to behave, document, plan, and code, including team agreements, standards, and conventions.

## General Rules
- **Write Technical Prose in English**: Write documentation, headings, explanations, and code comments/docstrings in English.
- **Preserve Official Contract Identifiers**: Keep exact Spanish field names, event types, rejection codes, and acceptance message strings defined by the challenge files in `05_urgencia/` (`eventos.jsonl`, `ejemplos_aceptacion.json`, `tiempos_objetivo.json`, `sistema_camas_simulado.md`) without translating them, so specs and tests remain 100% aligned with acceptance fixtures.
- **Single Source of Truth**: Avoid duplicating full schema definitions or API payloads across multiple documents; reference `docs/data-model.md` for tables/states and `docs/api-spec.yml` for HTTP contracts.

## Technical Documentation
Before making any commit or git push, or if asked to document a commit, ALWAYS review which technical documentation should be updated.

When updating documentation:
1. Review all recent changes in the codebase.
2. Identify which documentation files need updates based on the changes:
   - For data model or migration changes: Update `docs/data-model.md`.
   - For API endpoint, status code, or payload changes: Update `docs/api-spec.yml`.
   - For changes in libraries, environment variables, CLI commands, or setup steps: Update `docs/backend-standards.md` and `docs/development_guide.md`.
   - For new architectural decisions or resolved open points: Update `docs/backend-standards.md` (and keep `architecture.md` / `user-stories.md` reconciled if applicable).
3. Update each affected documentation file in English, maintaining consistency with existing documentation.
4. Ensure all documentation is properly formatted and follows the established structure.
5. Verify that all changes are accurately reflected in the documentation.
6. Report which files were updated and what changes were made.

## AI Specs

This rule establishes a mandatory process for the AI to:
- Learn from user feedback, guidance, and suggestions during interactions.
- Identify opportunities to improve existing Development Rules based on these learnings proactively.
- Keep the AI's assistance aligned with evolving project needs and user expectations.
- Incorporate user feedback into the AI's operational framework to maximize its value.

This rule is applicable after any interaction where the user provides explicit or implicit feedback, suggestions, corrections, new information, or expresses preferences. **The AI MUST actively analyze all user interactions for such learning opportunities, not only passively waiting for direct feedback, to proactively refine its understanding and the project's best practices.**

### Common Pitfalls and Anti-Patterns to Avoid

- **Skipping Approval Process:** Applying rule modifications without obtaining explicit user review and approval first.
- **Unlinked Proposals:** Proposing rule changes without clearly connecting them to the specific user feedback or insights gained from the interaction.
- **Imprecise Modifications:** Suggesting modifications without precisely identifying which rule or specific sections within a rule should be changed, hindering effective user review.
- **Unaddressed Feedback:** Not initiating the learning and review process when the user provides relevant feedback that could improve the rules.
- **Scope Creep:** Updating multiple unrelated rules simultaneously or making changes that exceed the scope of the feedback received.
- **Unprompted Rule Changes:** Modifying rules proactively when there is no direct connection to user feedback or a learning opportunity. Rule updates should be reactive and feedback-driven.
- **Missing Update Confirmation:** Failing to notify the user after a rule modification has been successfully implemented following their approval.
