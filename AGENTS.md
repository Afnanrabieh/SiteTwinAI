# Repository guidance

- Frontend routes live in `frontend/src/routes/`; keep the primary menu in `frontend/src/components/layout/nav.ts`.
- Route pages render inside the shared `AppShell` and use the shared page header and design tokens in `frontend/src/index.css`.
- Do not add sample projects, activity or figures to the app. The dashboard reads the signed-in user's projects and runs from Firestore (`getFirebaseOverview` in `frontend/src/features/projects/firebase-runs.ts`) and derives every figure in `frontend/src/features/projects/dashboard-summary.ts`; when there is no data it shows an empty state, and when Firestore fails it shows an error, never a fallback.
- Keep API transport in `frontend/src/services/api.ts`. Do not bypass it when wiring the UI to FastAPI.
- Keep the dashboard, new-project, and reports/history as the only sidebar destinations. Project workspaces remain per-project routes.
- Keep point-cloud algorithms out of the frontend. Each stage is a thin adapter in `backend/app/services/` over a student module that keeps the algorithm: preprocessing in `student1-data-preprocessing/sitetwin/`, FPFH alignment in `registration/`, and both the gravity-aware alignment (`registration_fix.py`) and the deviation comparison (`stage3_deviation.py`) in `student3-deviation-detection/`. When a module needs to be callable from the API, give its existing functions optional parameters or extract an entry point the CLI also calls; do not copy its maths into the adapter.
- Report every run's own before-and-after figures. Registration can return an alignment that fits worse than no alignment, so `verdict.improved` is surfaced in the UI; never present a run as a success without it. Report no accuracy figure for a real run: there is no ground-truth transformation to compare against.
- Firebase publishing is optional and must never fail a run. Keep it in `backend/app/services/firebase_sync.py`, keep its failures in the returned `firebase` status, and keep run documents under `users/{uid}/projects/{projectId}/runs/{runId}` so `firestore.rules` and the Reports page keep matching.
- Keep the committed synthetic test clouds in `sample-data/synthetic/`; the backend resolves them through `sample_dir()` in `backend/app/services/preprocessing.py`. Do not commit real or large datasets.
- Before handoff, run `npm run build`, `npm run lint`, and `npm test` from `frontend/`.
