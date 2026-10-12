import pytest
from fastapi.testclient import TestClient

from liveops.api import create_app
from liveops.config import Settings


@pytest.fixture
def client(tmp_path):
    s = Settings(database_url=f"sqlite:///{tmp_path}/t.db", today="2026-11-15")
    return TestClient(create_app(s))
