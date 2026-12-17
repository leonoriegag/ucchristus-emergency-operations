---
description: Frontend development standards (kept for LIDR Specboot framework completeness; GUI is out of scope for the current challenge).
globs: ["frontend/src/**/*.{js,jsx,ts,tsx}", "frontend/tsconfig.json", "frontend/package.json"]
alwaysApply: true
---

# Frontend Project Standards and Best Practices

> [!NOTE]
> **Out of Scope for Current Project:** Per the challenge specification (`Problema · Back-end e integracion.md`) and `architecture.md`, a Graphical User Interface (GUI) is explicitly **out of scope**. Delivery consists of the REST API, CLI (`src/urgencia/cli.py`), bed simulator (`src/simulador_camas/`), and automated test suites.
>
> This file is retained to preserve the LIDR Specboot `docs/` structure and serve as the baseline if a web dashboard is added in a future phase.

## Baseline Standards (If a Frontend Is Introduced)

- **Stack**: React 18+ with TypeScript (strict mode), functional components, and hooks.
- **Language**: All code, component names, comments, and UI/error handling logic in English (rendering Spanish domain labels only where required by user-facing copy).
- **Architecture**: Separate API client services (`src/services/`), reusable components (`src/components/`), and page views (`src/pages/`).
- **State & Error Handling**: Always handle loading, empty, and error states explicitly for async API calls (`GET /cola`, `GET /alertas`, `POST /asignaciones-box`).
- **Accessibility**: Use semantic HTML, keyboard navigation, and `aria-label` attributes on interactive controls.
- **Testing**: Component unit tests and browser E2E tests (Playwright MCP / Cypress) covering critical user workflows against the API.
- **Workflow**: Feature branches suffixed `-frontend`, ESLint + TypeScript checks passing before commit.
