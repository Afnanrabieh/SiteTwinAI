# SiteTwin AI

A local web application for comparing building design models with as-built LiDAR point clouds.

The frontend includes an interactive dashboard and analysis-workspace demo. Sample projects, scans, metrics, and anomalies on the dashboard and the `/projects/:projectId` analysis screen are **illustrative only**; they are not generated from real point clouds.

The point-cloud workspace is the measured half of the application. Four stages run for real through FastAPI: preprocessing, registration, deviation detection, and the 3D viewer that draws each stage's clouds. Completed registration and deviation runs are published to the signed-in user's Firebase project. The backend still has no durable upload storage outside the dataset workspace, no Azure deployment, and no large sample datasets.

## Structure

- `frontend/src/routes/`: `__root.tsx` app shell, dashboard (`index.tsx`), new project, project workspace, the point-cloud workspace (layout plus its Data input, Preprocessing, Registration, Deviation and 3D viewer pages), reports, settings, and fallback routes.
- `frontend/src/components/layout/`: responsive sidebar shell, nav definition (`nav.ts`), page header, and shell context.
- `frontend/src/components/common/`, `frontend/src/components/errors/`: badges, cards, labels, and the route error boundary.
- `frontend/src/components/workspace/`: lazily loaded Three.js views — the simulated comparison preview, the point-cloud viewer, and the side-by-side before/after comparison.
- `frontend/src/features/`: `projects/` demo project and dashboard data plus the local and Firestore stores, `analysis/` deterministic illustrative analysis and PDF report actions, `auth/` Firebase sign-in, `pointcloud/` dataset client state, stage definitions and cloud decoding.
- `frontend/src/services/api.ts`: REST client seam for the independent backend.
- `frontend/src/test/`: Vitest suites and setup.
- `backend/app/`: FastAPI entry point (`main.py`), in-memory state (`state.py`), routes in `api/`, Pydantic schemas in `schemas/`, and in `services/` the dataset storage plus one adapter per stage (`preprocessing.py`, `registration.py`, `deviation_detection.py`), the Firebase publisher (`firebase_sync.py`), and the report placeholder.
- `backend/tests/`: pytest suite for the point-cloud endpoints.
- `student1-data-preprocessing/`: the standalone Open3D preprocessing module (`sitetwin/`) with its own examples, tests, and validation run.
- `registration/`: the FPFH, RANSAC and ICP alignment module.
- `student3-deviation-detection/`: the deviation comparison (`stage3_deviation.py`), the gravity-aware alignment (`registration_fix.py`), and their experiments and results.
- `firestore.rules`: Firestore access rules for the per-user projects and their pipeline runs.
- `docs/`: architecture and REST API documentation (`architecture.md`, `api-documentation.md`), plus `design/`.
- `sample-data/synthetic/`: the committed synthetic `design.ply` / `as_built.ply` test pair; see `sample-data/README.md`.
- `experiments/archive/`: superseded exploratory material; nothing in the application imports it.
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

Dashboard project totals and new-project metadata are stored per Firebase user in Cloud Firestore at `users/{uid}/projects/{projectId}`. Create a Firestore database in the same Firebase project and publish the repository's `firestore.rules` from Firebase Console → Firestore Database → Rules. Existing demo projects remain illustrative, and the `/projects/:projectId` analysis screen is still a demo.

Completed pipeline runs are stored alongside those projects, at `users/{uid}/projects/{projectId}/runs/{runId}`, by the FastAPI service through Firebase Admin. Each run document holds what its module measured and links to the files it produced; the Reports page lists them under "Saved pipeline runs". To store those files too — the aligned cloud, the deviation report, the region table and the heatmap — create a Cloud Storage bucket in the same project and set `FIREBASE_STORAGE_BUCKET` for the backend. Without it the measurements are still stored and each run says so. Publishing never fails a run: a run with no session, or with Firebase unreachable, still returns its measurements and reports why nothing was saved.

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
