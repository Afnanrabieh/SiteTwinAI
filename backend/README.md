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

`backend/.env.example` documents the optional `ALLOWED_ORIGINS` setting. Uvicorn does not load `.env` files automatically; set the environment variable in the shell if overriding the local defaults.
