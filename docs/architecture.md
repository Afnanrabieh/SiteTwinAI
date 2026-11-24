# Architecture

## Components

- `frontend/src/routes/`: route-level pages and shared root shell. The dashboard is `/`; the project workspace is `/projects/:projectId`; New Project, Reports / History, and Settings are sibling routes.
- `frontend/src/components/app/`: responsive sidebar, page header, notifications, profile menu, toast, and shared UI elements.
- `frontend/src/components/workspace/`: lazily loaded Three.js / React Three Fiber comparison preview.
- `frontend/src/lib/`: dashboard sample data, local demo project/report store, deterministic analysis preview, and PDF report generator.
- `frontend/src/services/api.ts`: REST client contracts for future backend integration.
- `backend/`: FastAPI HTTP API with route, schema, and service modules.
- `docs/`: local setup and API documentation.

## State and persistence

The dashboard ships with 12 **illustrative** sample projects. The browser demo stores newly created project metadata and report-history entries in `localStorage`; selected upload file contents are neither persisted nor sent. These demo records are separate from FastAPI. The backend keeps project state in process memory; uploads return metadata receipts and are not stored. Restarting the backend clears backend state. No database or object storage is configured.

## Processing boundaries

Backend preprocessing, registration, deviation detection, and reporting are placeholders. The frontend analysis screen and PDF export use deterministic demo values to illustrate the planned experience and are labeled as simulated; they do not represent measured scan results. Wire the UI to backend analysis responses before using results for construction decisions.

## Route and navigation conventions

The sidebar items are defined in `frontend/src/components/app/nav.ts`. Keep the analysis workspace out of primary navigation. Shared colors, typography, and layouts live in `frontend/src/index.css`; route components should use those design tokens.
