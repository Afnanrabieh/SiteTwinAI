# Backend

## Setup
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
```

## Run
```powershell
python -m uvicorn app.main:app --reload --app-dir backend --host 127.0.0.1 --port 8001
```

`backend/.env.example` documents the available settings. The application package loads `backend/.env` on import, so values placed there reach the server without being exported in the shell; variables already set in the environment take precedence. Copy it to `backend/.env` and set `AUTH_SESSION_SECRET` to a long random value -- without it each start signs sessions with a throwaway key and everyone signed in is logged out on the next restart.

## Point-cloud processing

Each stage calls a module that lives outside this folder, so install their dependencies
into the same environment:

| Stage | Module | Service adapter |
|---|---|---|
| Preprocessing | `student1-data-preprocessing/sitetwin/` | `app/services/preprocessing.py` |
| Registration (`gravity`, default) | `student3-deviation-detection/registration_fix.py` | `app/services/registration.py` |
| Registration (`fpfh`) | `registration/` | `app/services/registration.py` |
| Deviation detection | `student3-deviation-detection/stage3_deviation.py` | `app/services/deviation_detection.py` |

```powershell
python -m pip install -r student1-data-preprocessing/requirements.txt
```

`backend/requirements.txt` already covers what the other three need (`open3d`, `numpy`,
`scipy`, `plotly`). Without a module `/api/pointcloud/{dataset_id}` still answers, with
`moduleAvailable`, `registrationAvailable` or `deviationAvailable` set to `false`, and the
endpoints that need it return `503`.

Stored clouds and every file a run produces live under `backend/data/pointcloud/` and are
gitignored, as is the local account database `backend/data/auth.db`, which is recreated
empty on first run. The bundled sample pair the `inputs/sample` endpoint copies lives in
`sample-data/synthetic/`. `docs/api-documentation.md` lists the endpoints and the
environment variables that relocate those paths.

A run also goes to Firebase when the request carries a session: measurements to Firestore,
and files to Cloud Storage if `FIREBASE_STORAGE_BUCKET` names an existing bucket. That step
is optional and never fails a run; the response's `firebase` field reports what happened.

## Tests

```powershell
python -m pytest backend/tests
```

The suite runs the real modules against the bundled synthetic pair, so it asserts
relationships between measured values rather than fixed figures. Tests for a module that
is not installed are skipped rather than failed. If pytest cannot create its temporary
directory on this machine, pass a writable one with `--basetemp`.
