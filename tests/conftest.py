import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as connection:
        yield connection


@pytest.fixture
def bank(client):
    return client.app.state.bank


@pytest.fixture(scope="session")
def frozen_dataset(tmp_path_factory):
    from dataset.freeze import freeze
    from generators.simulate import generate

    root = tmp_path_factory.mktemp("model-data")
    generate(root / "raw", seed=42, families=12, per_family=30)
    freeze([root / "raw"], root / "release")
    return root / "release"
