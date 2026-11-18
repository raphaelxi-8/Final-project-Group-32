"""Test setup: every test gets its own empty database and photo folder,
so the real trackly.db and photos/ are never touched."""
import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# Must be set before importing db/app: app.py creates the database on import.
_boot_dir = tempfile.mkdtemp(prefix="trackly-test-")
os.environ["TRACKLY_DB"] = os.path.join(_boot_dir, "boot.db")
os.environ["TRACKLY_PHOTOS"] = os.path.join(_boot_dir, "photos")

import app as app_module  # noqa: E402
import db  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(db, "PHOTO_DIR", str(tmp_path / "photos"))
    db.init_db()
    return app_module.app.test_client()


@pytest.fixture
def photo_dir():
    return db.PHOTO_DIR
