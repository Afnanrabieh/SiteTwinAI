# SiteTwin AI

A local web application for comparing building design models with as-built LiDAR point clouds.

The frontend includes an interactive dashboard and analysis-workspace demo. Sample projects, scans, metrics, and anomalies are **illustrative only**; they are not generated from real point clouds. The FastAPI backend still has no processing algorithms, durable upload storage, database, Azure deployment, or large sample datasets.

## Structure

- `frontend/src/routes/`: `__root.tsx` app shell, dashboard (`index.tsx`), new project, project workspace, reports, settings, and fallback routes.
- `frontend/src/components/app/`: responsive sidebar shell, nav definition, header, badges, cards, and notification context.
- `frontend/src/components/workspace/`: lazily loaded Three.js comparison workspace.
- `frontend/src/lib/`: demo project and dashboard data, local demo store, deterministic illustrative analysis, and PDF report actions.
- `frontend/src/services/api.ts`: REST client seam for the independent backend.
- `backend/`: FastAPI project, upload, and analysis routes; Pydantic schemas; and placeholder preprocessing, registration, deviation-detection, and report services.
- `docs/`: architecture and REST API documentation (`architecture.md`, `api-documentation.md`).
- `sample-data/README.md`: sample-data guidance only.
- `backend/.env.example`: documents the local CORS origins setting.
- `AGENTS.md`, `roadmap.md`: repository conventions and remaining integration work.

## Frontend setup

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Main navigation is Dashboard, New Project, and Reports / History. Project analysis opens at `/projects/:projectId`; Settings is reached from the profile menu. Demo project metadata and report history use browser local storage. Selected upload file contents are not uploaded or persisted.

Email/password registration, login, Google login, and password reset use Firebase Authentication. In Firebase Console, enable Email/Password and Google under Authentication → Sign-in method, create a Web app, then copy its API key, auth domain, project ID, and app ID into the `VITE_FIREBASE_*` entries in `frontend/.env` (see `frontend/.env.example`). Add the local frontend origins (`localhost` and `127.0.0.1`, port 5173) to Firebase Authentication's authorized domains.

Dashboard project totals and new-project metadata are stored per Firebase user in Cloud Firestore at `users/{uid}/projects/{projectId}`. Create a Firestore database in the same Firebase project and publish the repository's `firestore.rules` from Firebase Console → Firestore Database → Rules. Existing demo projects remain illustrative. Scan, deviation, and conformance totals only include real project records marked completed; the current point-cloud analysis flow is a demo and does not create measured scan results.

The FastAPI API verifies every Firebase ID token with Firebase Admin before creating or resolving the local user and issuing a SiteTwin session. It loads `backend/sitetwinai-firebase.json` automatically when present; alternatively use `FIREBASE_SERVICE_ACCOUNT_FILE`, `FIREBASE_SERVICE_ACCOUNT_JSON`, or Application Default Credentials. The credential must belong to the same Firebase project as the frontend. Install backend dependencies with `python -m pip install -r backend/requirements.txt`. The service-account file is ignored by Git; do not commit credentials. Set a unique `AUTH_SESSION_SECRET` before deployment.
During local development, Vite proxies `/api` to `VITE_API_BASE_URL` (default `http://127.0.0.1:8001`) so browser requests do not require cross-origin CORS handling. Restart Vite after changing its environment settings, and run the FastAPI server separately as described below.

## Frontend validation

```powershell
Set-Location frontend
npm run build
npm run lint
npm test
```

## Backend setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m uvicorn app.main:app --reload --app-dir backend --port 8001
```

Open `http://127.0.0.1:8001/api/health` and `http://127.0.0.1:8001/docs`.
The backend defaults to the two local Vite origins. To override them in PowerShell, set `$env:ALLOWED_ORIGINS` to a comma-separated list before starting Uvicorn.

## Backend validation

```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn app.main:app --app-dir backend
```

Project and upload state is explicitly development-only and in memory. Restarting the API clears it. Files are not stored.
