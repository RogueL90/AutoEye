"""Tests never read the developer's .env.autoeye or reach paid providers with real keys."""

import os

import pytest

PROVIDER_KEYS = {"OPENAI_KEY", "OPENAI_API_KEY", "RUNWARE_API_KEY", "AISA_API_KEY", "AE_BAND_ENABLED", "GLASSER_API_KEY",
                 # Feature switches a developer turns on locally; tests set them explicitly.
                 "AE_CLASSIFY_ACTIVITY", "AE_ALLOW_REMOTE_MEDIA", "AE_OPENAI_MODEL"}


@pytest.fixture(autouse=True)
def _no_real_secrets(monkeypatch):
    from autoeye import config

    monkeypatch.setattr(config, "load_env", lambda *args, **kwargs: None)
    for name in list(os.environ):
        if name in PROVIDER_KEYS or name.startswith("BAND_"):
            monkeypatch.delenv(name)
