"""Backend application package.

Importing this package loads ``backend/.env`` before any submodule reads its
settings. Several modules resolve configuration at import time -- most notably
``app.api.auth``, which derives the session signing key when it is first
imported -- so the file has to be read here, in the package root, rather than in
``app.main``. Loading it from ``app.main`` would be too late for anything
imported alongside it, and would leave the server signing sessions with a
throwaway key even though ``AUTH_SESSION_SECRET`` was configured.

Real environment variables win: values already present in the environment are
left alone, so a deployment that exports its own settings is unaffected by a
stray ``.env`` on disk. The file is optional, and a missing one is not an error.
"""

from pathlib import Path

from dotenv import load_dotenv

# backend/app/__init__.py -> parents[1] is backend/.
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"

load_dotenv(ENV_FILE, override=False)
