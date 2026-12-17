import pytest
from fastapi.testclient import TestClient

from ai_chief_of_staff.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client