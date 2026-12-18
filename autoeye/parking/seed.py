"""Seed hook for `scripts/ae.py init`: loads the parking fixture catalog once."""

from . import sources


def load(tx, dataset):
    if not tx.execute("SELECT 1 FROM lots LIMIT 1").fetchone():
        sources.seed(tx)
