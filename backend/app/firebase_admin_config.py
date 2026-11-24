"""Firebase Admin app configuration for the FastAPI backend."""

import json
import os
from pathlib import Path

import firebase_admin
from fastapi import HTTPException, status
from firebase_admin import credentials


def get_firebase_app() -> firebase_admin.App:
    """Return the initialized Firebase app, creating it from configured credentials once."""
    try:
        return firebase_admin.get_app()
    except ValueError:
        service_account_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
        if service_account_json:
            try:
                credential = credentials.Certificate(json.loads(service_account_json))
            except (ValueError, TypeError) as exc:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "Firebase service account configuration is invalid",
                ) from exc
        else:
            service_account_file = os.getenv("FIREBASE_SERVICE_ACCOUNT_FILE")
            default_service_account = Path(__file__).resolve().parents[1] / "sitetwinai-firebase.json"
            credential_path = Path(service_account_file) if service_account_file else default_service_account
            if credential_path.is_file():
                try:
                    credential = credentials.Certificate(str(credential_path))
                except (ValueError, TypeError) as exc:
                    raise HTTPException(
                        status.HTTP_503_SERVICE_UNAVAILABLE,
                        "Firebase service account file is invalid",
                    ) from exc
            else:
                try:
                    credential = credentials.ApplicationDefault()
                except Exception as exc:
                    raise HTTPException(
                        status.HTTP_503_SERVICE_UNAVAILABLE,
                        "Firebase Admin credentials are not configured",
                    ) from exc

        credential_project_id = getattr(credential, "project_id", None)
        configured_project_id = os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
        if (
            credential_project_id
            and configured_project_id
            and credential_project_id != configured_project_id
        ):
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Firebase project configuration does not match the service account",
            )
        project_id = credential_project_id or configured_project_id
        options = {"projectId": project_id} if project_id else None
        try:
            return firebase_admin.initialize_app(credential, options=options)
        except Exception as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Firebase Admin could not be initialized",
            ) from exc
