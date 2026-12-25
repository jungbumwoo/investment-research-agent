import pytest


@pytest.fixture
def migrated_database(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'research.db'}")
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def client(migrated_database):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        yield client
