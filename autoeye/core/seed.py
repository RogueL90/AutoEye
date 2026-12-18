"""Idempotent fixture loader run by `ae.py init` after all migrations.

Shared fixture: owner-demo (the demo owner) plus two isolated test owners for
authorization tests. Domain owners add their own rows through `autoeye.<domain>.seed`
when present (load(tx, dataset)).
"""

import importlib

from . import db
from .util import iso

DATASETS = {"sf-demo"}
OWNERS = [("owner-demo", "Demo driver"), ("owner-test-a", "Isolation test A"), ("owner-test-b", "Isolation test B")]


def load(dataset: str = "sf-demo") -> dict:
    if dataset not in DATASETS:
        raise ValueError(f"unknown fixture dataset {dataset!r}")
    loaded = {"owners": 0, "domains": []}
    with db.tx() as tx:
        for owner_id, name in OWNERS:
            cur = tx.execute(
                "INSERT OR IGNORE INTO owners(id, name, created_at) VALUES (?,?,?)", (owner_id, name, iso())
            )
            loaded["owners"] += cur.rowcount
        for domain in ("parking", "recovery"):
            try:
                module = importlib.import_module(f"autoeye.{domain}.seed")
            except ImportError:
                continue
            module.load(tx, dataset)
            loaded["domains"].append(domain)
    return loaded
