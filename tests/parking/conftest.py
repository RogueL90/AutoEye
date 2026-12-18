import pytest
from harness import isolated


@pytest.fixture
def platform(tmp_path, monkeypatch):
    with isolated(tmp_path, monkeypatch) as instance:
        yield instance
