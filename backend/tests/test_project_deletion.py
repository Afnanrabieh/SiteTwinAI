"""Deleting a project removes its files, runs and document, and only that project's.

Firestore is an in-memory stand-in here: these check which paths are deleted, in what
circumstances, not that a real Firestore accepted the calls.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api import projects as projects_api  # noqa: E402
from app.main import app  # noqa: E402
from app.services import analysis_runs, run_archive  # noqa: E402
from app.services import dataset_storage as storage  # noqa: E402


class FakeNode:
    """A document or a collection, addressed by path."""

    def __init__(self, store: dict, path: str) -> None:
        self.store, self.path = store, path

    def collection(self, name: str) -> "FakeNode":
        return FakeNode(self.store, f"{self.path}/{name}")

    document = collection

    def get(self) -> SimpleNamespace:
        return SimpleNamespace(exists=self.path in self.store, to_dict=lambda: self.store.get(self.path))

    def list_documents(self) -> list["FakeNode"]:
        return [FakeNode(self.store, p) for p in self.store if p.startswith(f"{self.path}/")]

    def delete(self) -> None:
        self.store.pop(self.path, None)


class FakeBatch:
    def __init__(self) -> None:
        self.pending: list[FakeNode] = []

    def delete(self, node: FakeNode) -> None:
        self.pending.append(node)

    def commit(self) -> None:
        for node in self.pending:
            node.delete()


@pytest.fixture
def store(tmp_path, monkeypatch) -> dict:
    import firebase_admin.firestore as admin_firestore

    from app import firebase_admin_config

    documents = {
        "users/uid-1/projects/mine": {"datasetId": "mine"},
        "users/uid-1/projects/mine/runs/r1": {},
        "users/uid-1/projects/mine/runs/r2": {},
        "users/uid-1/projects/other": {"datasetId": "other"},
        "users/uid-1/projects/other/runs/r3": {},
        "users/uid-2/projects/theirs": {"datasetId": "theirs"},
    }
    client = SimpleNamespace(collection=lambda name: FakeNode(documents, name), batch=FakeBatch)
    monkeypatch.setenv("SITETWIN_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("FIREBASE_STORAGE_BUCKET", raising=False)
    monkeypatch.setattr(firebase_admin_config, "get_firebase_app", lambda: object())
    monkeypatch.setattr(admin_firestore, "client", lambda app=None: client)
    for dataset_id in ("mine", "other", "theirs"):
        storage.write_metadata(dataset_id, storage.empty_metadata())
        run_archive.archive(dataset_id, "r1", {}, {})
    return documents


@pytest.fixture
def client(monkeypatch) -> TestClient:
    monkeypatch.setattr(projects_api, "verify_session", lambda _authorization: {"id": "firebase:uid-1"})
    return TestClient(app)


def _on_disk(dataset_id: str) -> list[bool]:
    return [storage.dataset_dir(dataset_id).exists(), (run_archive.archive_root() / dataset_id).exists()]


def test_everything_under_the_project_is_deleted_and_nothing_else(client, store) -> None:
    response = client.delete("/api/projects/mine")
    assert response.status_code == 200, response.text
    assert response.json() == {"projectId": "mine", "deletedRuns": 2}
    assert sorted(store) == [
        "users/uid-1/projects/other", "users/uid-1/projects/other/runs/r3", "users/uid-2/projects/theirs",
    ]
    assert _on_disk("mine") == [False, False]
    assert _on_disk("other") == [True, True]
    assert client.delete("/api/projects/mine").status_code == 404


def test_another_users_project_cannot_be_deleted(client, store) -> None:
    assert client.delete("/api/projects/theirs").status_code == 404
    assert "users/uid-2/projects/theirs" in store
    assert _on_disk("theirs") == [True, True]


def test_a_session_is_required(store) -> None:
    assert TestClient(app).delete("/api/projects/mine").status_code == 401
    assert "users/uid-1/projects/mine" in store


def test_a_project_with_a_running_analysis_is_refused(client, store) -> None:
    storage.record_analysis("mine", analysis_runs.start_record("r9", "mine", "mine", analysis_runs.now()))
    assert client.delete("/api/projects/mine").status_code == 409
    assert "users/uid-1/projects/mine" in store and _on_disk("mine") == [True, True]


def test_a_firestore_failure_is_an_error_and_can_be_retried(client, store, monkeypatch) -> None:
    def fail(self) -> None:
        raise RuntimeError("unreachable")

    with monkeypatch.context() as patch:
        patch.setattr(FakeBatch, "commit", fail)
        assert client.delete("/api/projects/mine").status_code == 503
    assert "users/uid-1/projects/mine" in store
    assert client.delete("/api/projects/mine").status_code == 200


def test_a_file_that_cannot_be_removed_keeps_the_project_listed(client, store, monkeypatch) -> None:
    def locked(_path) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(storage.shutil, "rmtree", locked)
    assert client.delete("/api/projects/mine").status_code == 500
    assert "users/uid-1/projects/mine" in store


def test_cloud_storage_files_are_deleted_by_project_prefix(client, store, monkeypatch) -> None:
    from firebase_admin import storage as firebase_storage

    deleted: list[str] = []

    def list_blobs(prefix: str) -> list[SimpleNamespace]:
        return [SimpleNamespace(delete=lambda: deleted.append(prefix))]

    monkeypatch.setenv("FIREBASE_STORAGE_BUCKET", "bucket")
    monkeypatch.setattr(firebase_storage, "bucket", lambda name, app=None: SimpleNamespace(list_blobs=list_blobs))
    assert client.delete("/api/projects/mine").status_code == 200
    assert deleted == ["users/uid-1/projects/mine/"]
