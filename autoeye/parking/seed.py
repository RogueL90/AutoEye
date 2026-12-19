"""Fixture hook used by A's migration/init command."""

import os
from . import history, sources


def load(tx, dataset):
    if dataset != "sf-demo":
        raise ValueError("Unknown parking fixture")
    if os.getenv("AE_MODE", "replay") != "replay":
        return
    sources.seed(tx)
    if os.getenv("AE_HISTORY_SOURCE", "fixture") == "fixture":
        history.seed_fixture(tx)
