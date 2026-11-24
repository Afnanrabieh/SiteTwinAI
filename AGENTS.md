# Repository guidance

- Frontend routes live in `frontend/src/routes/`; keep the primary menu in `frontend/src/components/app/nav.ts`.
- Route pages render inside the shared `AppShell` and use the shared page header and design tokens in `frontend/src/index.css`.
- Keep demo content in `frontend/src/lib/dashboard-data.ts` and `frontend/src/lib/projects.ts`. Mark all generated analysis and reports as illustrative; never present demo metrics as measured scan results.
- Keep API transport in `frontend/src/services/api.ts`. Do not bypass it when wiring the UI to FastAPI.
- Keep the dashboard, new-project, and reports/history as the only sidebar destinations. Project workspaces remain per-project routes.
- Keep point-cloud algorithms out of the frontend. The FastAPI processing service modules remain separate extension points.
- Before handoff, run `npm run build`, `npm run lint`, and `npm test` from `frontend/`.
