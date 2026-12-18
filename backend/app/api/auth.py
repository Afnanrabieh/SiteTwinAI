"""Email/password and Google account authentication."""

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field

from app.firebase_admin_config import get_firebase_app
from firebase_admin import auth as firebase_auth

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "auth.db"
DB_PATH = Path(os.getenv("AUTH_DB_PATH", DEFAULT_DB_PATH)).expanduser()


def _session_secret() -> str:
    """The key that signs session tokens.

    There is deliberately no literal fallback. A default written here would be
    published with the source, and anyone holding it could mint a valid token for any
    user id -- no password and no database access needed. When the variable is unset a
    random per-process key is generated instead: sessions then stop working when the
    server restarts, which is a development inconvenience rather than a way in. Set
    AUTH_SESSION_SECRET to keep sessions valid across restarts.
    """
    configured = (os.getenv("AUTH_SESSION_SECRET") or "").strip()
    if configured:
        return configured
    logger.warning(
        "AUTH_SESSION_SECRET is not set; signing sessions with a random key for this "
        "process only. Sessions will not survive a restart. Set it to a long random "
        "value to keep them."
    )
    return secrets.token_urlsafe(48)


SESSION_SECRET = _session_secret()
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7
PBKDF2_ITERATIONS = 200_000


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class SignupRequest(Credentials):
    name: str = Field(min_length=2, max_length=80)


class GoogleRequest(BaseModel):
    id_token: str


class FirebaseRequest(BaseModel):
    token: str = Field(min_length=1)


class AuthResponse(BaseModel):
    token: str
    user: dict


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def _initialize() -> None:
    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_salt TEXT,
                password_hash TEXT,
                provider TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


_initialize()


def _encode(value: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).decode().rstrip("=")


def _decode(value: str) -> dict:
    padded = value + "=" * (-len(value) % 4)
    return json.loads(base64.urlsafe_b64decode(padded.encode()).decode())


def _session_token(user_id: str) -> str:
    payload = {"sub": user_id, "exp": int(time.time()) + SESSION_TTL_SECONDS}
    encoded_payload = _encode(payload)
    signature = hmac.new(
        SESSION_SECRET.encode(),
        encoded_payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{encoded_payload}.{signature}"


def _verify_session(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    token = authorization.removeprefix("Bearer ").strip()
    try:
        encoded_payload, signature = token.rsplit(".", 1)
        expected = hmac.new(
            SESSION_SECRET.encode(),
            encoded_payload.encode(),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError
        payload = _decode(encoded_payload)
        if payload["exp"] < time.time():
            raise ValueError
    except (ValueError, KeyError, json.JSONDecodeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired or invalid")

    with _connect() as connection:
        row = connection.execute(
            "SELECT id, name, email, provider FROM users WHERE id = ?",
            (payload["sub"],),
        ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    return dict(row)


def _password_hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        PBKDF2_ITERATIONS,
    ).hex()


def _public_user(row: sqlite3.Row) -> dict:
    name = row["name"]
    parts = name.strip().split()
    initials = "".join(part[0] for part in parts[:2]).upper()
    return {
        "id": row["id"],
        "name": name,
        "email": row["email"],
        "initials": initials or name[:2].upper(),
        "provider": row["provider"],
    }


@router.post("/signup", response_model=AuthResponse)
def signup(request: SignupRequest) -> AuthResponse:
    email = str(request.email).lower().strip()
    with _connect() as connection:
        existing = connection.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if existing:
            raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

        user_id = secrets.token_urlsafe(18)
        salt = secrets.token_hex(16)
        password_hash = _password_hash(request.password, salt)
        now = datetime.now(timezone.utc).isoformat()
        connection.execute(
            """
            INSERT INTO users (id, name, email, password_salt, password_hash, provider, created_at)
            VALUES (?, ?, ?, ?, ?, 'email', ?)
            """,
            (user_id, request.name.strip(), email, salt, password_hash, now),
        )
        row = connection.execute(
            "SELECT id, name, email, provider FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    return AuthResponse(token=_session_token(user_id), user=_public_user(row))


@router.post("/login", response_model=AuthResponse)
def login(request: Credentials) -> AuthResponse:
    email = str(request.email).lower().strip()
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT id, name, email, password_salt, password_hash, provider
            FROM users WHERE email = ?
            """,
            (email,),
        ).fetchone()

    if row is None or row["provider"] != "email":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    candidate = _password_hash(request.password, row["password_salt"])
    if not hmac.compare_digest(candidate, row["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return AuthResponse(token=_session_token(row["id"]), user=_public_user(row))


@router.post("/google", response_model=AuthResponse)
def google_login(request: GoogleRequest) -> AuthResponse:
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    if not client_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google login is not configured")

    query = urllib.parse.urlencode({"id_token": request.id_token})
    try:
        with urllib.request.urlopen(
            f"https://oauth2.googleapis.com/tokeninfo?{query}",
            timeout=10,
        ) as response:
            payload = json.loads(response.read().decode())
    except Exception as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google token could not be verified") from exc

    if payload.get("aud") != client_id or payload.get("email_verified") not in (True, "true"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google account")

    email = str(payload["email"]).lower().strip()
    name = str(payload.get("name") or email.split("@")[0]).strip()
    with _connect() as connection:
        row = connection.execute(
            "SELECT id, name, email, provider FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if row is None:
            user_id = secrets.token_urlsafe(18)
            now = datetime.now(timezone.utc).isoformat()
            connection.execute(
                """
                INSERT INTO users (id, name, email, password_salt, password_hash, provider, created_at)
                VALUES (?, ?, ?, NULL, NULL, 'google', ?)
                """,
                (user_id, name, email, now),
            )
            row = connection.execute(
                "SELECT id, name, email, provider FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()

    return AuthResponse(token=_session_token(row["id"]), user=_public_user(row))


@router.post("/firebase", response_model=AuthResponse)
def firebase_login(request: FirebaseRequest) -> AuthResponse:
    try:
        decoded = firebase_auth.verify_id_token(request.token, app=get_firebase_app())
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "Firebase ID token verification failed (%s): %s",
            type(exc).__name__,
            exc,
        )
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Firebase token could not be verified. Ensure the frontend and backend use the same Firebase project and valid Admin credentials.",
        ) from exc

    email = str(decoded.get("email") or "").lower().strip()
    if not email:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Firebase account does not have an email address")
    name = str(decoded.get("name") or email.split("@")[0]).strip()
    provider = str((decoded.get("firebase") or {}).get("sign_in_provider") or "")
    with _connect() as connection:
        row = connection.execute(
            "SELECT id, name, email, provider FROM users WHERE email = ?", (email,)
        ).fetchone()
        if row is None:
            user_id = f"firebase:{decoded['uid']}"
            now = datetime.now(timezone.utc).isoformat()
            try:
                connection.execute(
                    """INSERT INTO users (id, name, email, password_salt, password_hash, provider, created_at)
                       VALUES (?, ?, ?, NULL, NULL, ?, ?)""",
                    (user_id, name, email, "google" if provider == "google.com" else "email", now),
                )
            except sqlite3.IntegrityError:
                # A simultaneous first login may have inserted the same account.
                pass
            row = connection.execute(
                "SELECT id, name, email, provider FROM users WHERE email = ?", (email,)
            ).fetchone()

    if row is None:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Could not create account")
    return AuthResponse(token=_session_token(row["id"]), user=_public_user(row))


@router.get("/me")
def me(authorization: str | None = Header(default=None)) -> dict:
    return {"user": _verify_session(authorization)}


def verify_session(authorization: str | None) -> dict:
    """The signed-in user behind an Authorization header, or 401."""
    return _verify_session(authorization)


def session_user_id(authorization: str | None) -> str | None:
    """The signed-in user's id, or None when the request carries no session.

    Routes that work with or without a session use this: an invalid or expired token is
    still rejected, but a request that simply never presented one is not. It lets the
    point-cloud endpoints run for an unauthenticated local client while still knowing
    whose Firebase project to publish a run to when a session is present.
    """
    if authorization is None:
        return None
    return _verify_session(authorization)["id"]
