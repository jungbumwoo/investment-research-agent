import os
from uuid import uuid4

import pytest


@pytest.fixture(autouse=True)
def fixed_model(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "fixed")


@pytest.fixture
def migrated_database(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    mysql_url = os.getenv("TEST_MYSQL_URL")
    if not mysql_url:
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'research.db'}")
        command.upgrade(Config("alembic.ini"), "head")
        yield
        return

    # 테스트마다 직접 만든 임시 스키마만 사용하고 정리한다.
    admin = create_engine(mysql_url, isolation_level="AUTOCOMMIT")
    schema = f"test_research_{uuid4().hex}"
    try:
        with admin.connect() as connection:
            connection.exec_driver_sql(f"CREATE DATABASE {schema} CHARACTER SET utf8mb4")
            try:
                url = admin.url.set(database=schema)
                monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
                command.upgrade(Config("alembic.ini"), "head")
                yield
            finally:
                connection.exec_driver_sql(f"DROP DATABASE {schema}")
    finally:
        admin.dispose()


@pytest.fixture
def client(migrated_database):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        yield client
